"""Reminder + escalation tasks (design §41).

Dedupe: one Notification per (template, recipient, related). The related
id carries the reminder offset (``<obligation_id>:due-<days>``) so each
offset fires once even when the task runs daily.
"""
import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.forms.models import ReportingObligation
from .services import queue_notification, send_queued_notifications

logger = logging.getLogger(__name__)


def _obligation_recipient(obligation):
    """(recipient_type, recipient_id, youth_or_None) for an obligation."""
    if obligation.youth_id:
        return "youth", str(obligation.youth_id), obligation.youth
    if obligation.group_id:
        treasurer = (obligation.group.memberships
                     .filter(role="treasurer", left_on__isnull=True)
                     .select_related("youth").first())
        if treasurer is not None:
            return "youth", str(treasurer.youth_id), treasurer.youth
        return "group", str(obligation.group_id), None
    return None, None, None


def _group_name(obligation):
    if obligation.group_id:
        return obligation.group.name
    if obligation.youth_id:
        return f"{obligation.youth.first_name} {obligation.youth.last_name}"
    return "your group"


def _queue_due(obligation, template_key, offset_label):
    recipient_type, recipient_id, youth = _obligation_recipient(obligation)
    if recipient_type is None:
        return "no_recipient"
    phone = youth.phone_e164 if youth is not None else ""
    language = youth.preferred_language if youth is not None else "en"
    notification = queue_notification(
        template_key=template_key, recipient_type=recipient_type,
        recipient_id=recipient_id, phone=phone,
        body_vars={"group": _group_name(obligation),
                   "due_date": obligation.due_date.isoformat()},
        channel="sms", related_type="ReportingObligation",
        related_id=f"{obligation.pk}:{offset_label}", language=language)
    if notification is None:
        return "no_consent"
    return "queued" if getattr(notification, "_was_created", True) else "duplicate"


@shared_task
def send_due_reminders():
    """Queue report-due / overdue reminders per the assignment schedule.

    Offsets come from ``FormAssignment.schedule_rule.reminder_offsets_days``
    (default ``[2]`` — remind 2 days before the due date). Overdue
    obligations get the ``report_overdue`` template once.
    """
    today = timezone.localdate()
    queued = duplicates = no_consent = 0
    obligations = (ReportingObligation.objects
                   .filter(status__in=("upcoming", "due", "overdue"))
                   .select_related("assignment", "group", "youth"))
    for obligation in obligations:
        offsets = (obligation.assignment.schedule_rule or {}).get(
            "reminder_offsets_days", [2]) or [2]
        if obligation.status in ("upcoming", "due"):
            for offset in offsets:
                if obligation.due_date == today + timedelta(days=int(offset)):
                    result = _queue_due(obligation, "report_due", f"due-{offset}")
                    if result == "queued":
                        queued += 1
                    elif result == "duplicate":
                        duplicates += 1
                    elif result == "no_consent":
                        no_consent += 1
        if obligation.due_date < today and obligation.status in ("due", "overdue"):
            result = _queue_due(obligation, "report_overdue", "overdue")
            if result == "queued":
                queued += 1
            elif result == "duplicate":
                duplicates += 1
            elif result == "no_consent":
                no_consent += 1
    # Hand the queue to the sender in the same run (eager-safe).
    sent = send_queued_notifications()
    return {"queued": queued, "duplicates": duplicates, "no_consent": no_consent,
            "sent": sent}


@shared_task
def send_overdue_escalations():
    """Escalate obligations still overdue after their grace period.

    Notifies the obligation's escalated_to staff member (in-app) once per
    obligation; if none is set, the region's field officers are skipped and
    the item is counted as unassigned.
    """
    today = timezone.localdate()
    escalated = unassigned = 0
    obligations = (ReportingObligation.objects
                   .filter(status="overdue", due_date__lt=today)
                   .select_related("escalated_to", "group", "youth"))
    for obligation in obligations:
        if obligation.grace_until and obligation.grace_until >= today:
            continue
        staff = obligation.escalated_to
        if staff is None:
            unassigned += 1
            continue
        notification = queue_notification(
            template_key="report_overdue", recipient_type="staff",
            recipient_id=str(staff.pk), phone=getattr(staff, "phone_e164", ""),
            body_vars={"group": _group_name(obligation),
                       "due_date": obligation.due_date.isoformat()},
            channel="in_app", related_type="ReportingObligation",
            related_id=f"{obligation.pk}:escalation")
        if notification is not None:
            escalated += 1
    return {"escalated": escalated, "unassigned": unassigned}


@shared_task
def send_approval_reminders():
    """Remind finance officers about items waiting for approval.

    Covers settlements in ``computed`` (awaiting approval) and purchase
    orders in ``pending_approval`` older than 2 days. Recipients are staff
    in the ``finance_officer`` auth group; in-app channel.
    """
    from apps.harvest.models import Settlement
    from apps.inputs.models import PurchaseOrder

    today = timezone.localdate()
    cutoff = today - timedelta(days=2)
    officers = list(_finance_officers())
    if not officers:
        return {"reminded": 0, "items": 0, "officers": 0}
    items = []
    for settlement in Settlement.objects.filter(status="computed"):
        items.append(("settlement", settlement.code, settlement.created_at.date()))
    for order in PurchaseOrder.objects.filter(status="pending_approval"):
        items.append(("purchase order", order.code, order.created_at.date()))
    reminded = 0
    for item_type, code, created_on in items:
        if created_on > cutoff:
            continue
        waiting_days = (today - created_on).days
        for officer in officers:
            notification = queue_notification(
                template_key="approval_waiting", recipient_type="staff",
                recipient_id=str(officer.pk), phone=getattr(officer, "phone_e164", ""),
                body_vars={"item_type": item_type, "code": code,
                           "waiting_days": str(waiting_days)},
                channel="in_app", related_type="ApprovalReminder",
                related_id=f"{item_type}:{code}")
            if notification is not None:
                reminded += 1
    return {"reminded": reminded, "items": len(items), "officers": len(officers)}


def _finance_officers():
    from apps.accounts.models import StaffUser
    return StaffUser.objects.filter(groups__name="finance_officer", is_active=True)
