from celery import shared_task
from django.utils import timezone

# Handler registry: event_type -> callable(event). Handlers must be
# idempotent — the relay may deliver an event more than once.
OUTBOX_HANDLERS = {}


def register_outbox_handler(event_type, handler):
    OUTBOX_HANDLERS[event_type] = handler


def _handle_issue_escalated(event):
    """issue.escalated -> in-app notification to the issue owner / PM.

    Payload carries issue_id (see fieldwork/services.py). Idempotent:
    the notification dedupe key is the event id, so a redelivered event
    creates no second notification.
    """
    from apps.fieldwork.models import Issue
    from apps.messaging.services import queue_notification

    issue_id = (event.payload or {}).get("issue_id")
    issue = Issue.objects.filter(pk=issue_id).first()
    if issue is None:
        return
    owner = getattr(issue, "owner", None) or getattr(issue, "reported_by", None)
    recipient_id = str(getattr(owner, "pk", "") or "")
    queue_notification(
        template_key="task_overdue", recipient_type="staff",
        recipient_id=recipient_id, phone=getattr(owner, "phone_e164", ""),
        body_vars={"title": f"Issue {issue.pk}: {getattr(issue, 'title', '')}",
                   "due_date": ""},
        channel="in_app", related_type="OutboxEvent",
        related_id=f"issue-escalated:{event.pk}")


def _handle_report_sent(event):
    """report.sent is already the terminal action; the handler only
    records that the event was delivered (relay marks it processed)."""
    return


register_outbox_handler("issue.escalated", _handle_issue_escalated)
register_outbox_handler("report.sent", _handle_report_sent)


@shared_task
def outbox_relay():
    """Publish pending outbox events (40). Handlers are idempotent.

    Events with no registered handler are left pending with last_error
    set, so they are never silently dropped. Returns the pending count
    observed at the start of the run.
    """
    from .models import OutboxEvent
    pending = list(OutboxEvent.objects.filter(processed_at__isnull=True)[:100])
    count = len(pending)
    for event in pending:
        handler = OUTBOX_HANDLERS.get(event.event_type)
        event.attempts += 1
        if handler is None:
            event.last_error = "no handler registered"
            event.save(update_fields=["attempts", "last_error"])
            continue
        try:
            handler(event)
        except Exception as exc:  # noqa: BLE001 - one bad event must not stop the relay
            event.last_error = str(exc)[:1000]
            event.save(update_fields=["attempts", "last_error"])
            continue
        event.processed_at = timezone.now()
        event.last_error = ""
        event.save(update_fields=["attempts", "processed_at", "last_error"])
    return {"pending": count}


@shared_task
def sync_health_snapshot():
    """Periodic sync-health snapshot (append-only addition to core tasks)."""
    from .models import OutboxEvent
    from apps.harvest.models import PaymentInstruction
    return {
        "unprocessed_outbox_events": OutboxEvent.objects.filter(processed_at__isnull=True).count(),
        "failed_payments": PaymentInstruction.objects.filter(status="failed").count(),
    }
