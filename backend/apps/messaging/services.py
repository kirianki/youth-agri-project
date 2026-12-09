"""SMS / USSD messaging (design §41).

Rules
-----
* Every outbound message goes through a :class:`Notification` row — services
  never call the provider directly.
* Youth SMS requires an active messaging Consent (people.Consent); without
  it the message is skipped, never sent.
* Dedupe: one Notification per (template, recipient, related) — enforced by
  the DB unique constraint and mirrored here with get_or_create.
* Full phone numbers and message bodies are never logged — only last4.
"""
import logging
import os
import re
import uuid
from string import Formatter

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import MessageTemplate, Notification

logger = logging.getLogger(__name__)

# Design §41 template set (EN + SW). The DB row wins when present; these
# defaults seed missing rows on demand so messaging works before/without
# running the reference-data seed.
DEFAULT_TEMPLATES = {
    "report_due": ("sms",
        "Reminder: your crop report for {group} is due on {due_date}. Please submit in the app.",
        "Kumbusho: ripoti yako ya zao kwa {group} inatakiwa {due_date}. Tafadhali tuma kwa app.",
        ["group", "due_date"]),
    "report_overdue": ("sms",
        "Overdue: your crop report for {group} was due on {due_date}. Please submit today.",
        "Imechelewa: ripoti yako ya zao kwa {group} ilitakiwa {due_date}. Tafadhali tuma leo.",
        ["group", "due_date"]),
    "submission_accepted": ("sms",
        "Thank you. Your report for {group} was accepted.",
        "Asante. Ripoti yako kwa {group} imekubaliwa.",
        ["group"]),
    "submission_queried": ("sms",
        "Your report for {group} was queried: {query}. Please correct and resubmit.",
        "Ripoti yako kwa {group} ina swali: {query}. Tafadhali rekebisha na utume tena.",
        ["group", "query"]),
    "training_invitation": ("sms",
        "You are invited to training: {title} on {date} at {venue}. Please confirm attendance.",
        "Umealikwa kwenye mafunzo: {title} tarehe {date} huko {venue}. Tafadhali thibitisha kuhudhuria.",
        ["title", "date", "venue"]),
    "distribution_day": ("sms",
        "Inputs distribution for {group} is on {date} at {venue}. Bring your acknowledgement.",
        "Ugavi wa pembejeo kwa {group} ni {date} huko {venue}. Lete uthibitisho wako.",
        ["group", "date", "venue"]),
    "harvest_day": ("sms",
        "Harvest collection for {group} is on {date} at {venue}. Bring your produce.",
        "Ukusanyaji wa mavuno kwa {group} ni {date} huko {venue}. Lete mazao yako.",
        ["group", "date", "venue"]),
    "settlement_ready": ("sms",
        "Your settlement for {group} is ready: KES {amount}. Payment will follow shortly.",
        "Malipo yako ya makubaliano kwa {group} yako tayari: KES {amount}. Malipo yatafuata hivi karibuni.",
        ["group", "amount"]),
    "payment_sent": ("sms",
        "Your payment of KES {amount} has been sent via M-Pesa.",
        "Malipo yako ya KES {amount} yametumwa kupitia M-Pesa.",
        ["amount"]),
    "payment_failed": ("sms",
        "Payment {code} of KES {amount} needs manual review. Please contact the project office.",
        "Malipo {code} ya KES {amount} yanahitaji ukaguzi wa mkono. Tafadhali wasiliana na ofisi ya mradi.",
        ["code", "amount"]),
    "lease_due": ("sms",
        "Reminder: lease payment of KES {amount} for {parcel} is due on {due_date}.",
        "Kumbusho: malipo ya ukodishaji wa KES {amount} kwa {parcel} yanatakiwa {due_date}.",
        ["amount", "parcel", "due_date"]),
    "approval_waiting": ("sms",
        "Approval waiting: {item_type} {code} has been waiting {waiting_days} days.",
        "Idhini inasubiriwa: {item_type} {code} imesubiri siku {waiting_days}.",
        ["item_type", "code", "waiting_days"]),
    "task_overdue": ("sms",
        "Overdue task: {title} was due on {due_date}. Please update its status.",
        "Kazi iliyochelewa: {title} ilitakiwa {due_date}. Tafadhali sasisha hali yake.",
        ["title", "due_date"]),
}


class MissingTemplateVariable(ValueError):
    pass


class TemplateNotFound(ValueError):
    pass


class ProviderError(Exception):
    """SMS provider rejected the request / is unreachable."""


def _env(name, default=None):
    value = getattr(settings, name, None)
    if value in (None, ""):
        value = os.environ.get(name, default)
    return value if value not in (None, "") else default


def _last4(phone):
    return str(phone or "")[-4:] if phone else ""


def get_or_create_template(template_key):
    """Return the DB template, creating it from DEFAULT_TEMPLATES if needed."""
    template = MessageTemplate.objects.filter(key=template_key).first()
    if template is not None:
        return template
    default = DEFAULT_TEMPLATES.get(template_key)
    if default is None:
        raise TemplateNotFound(f"No message template {template_key!r}")
    channel, body_en, body_sw, variables = default
    template, _ = MessageTemplate.objects.get_or_create(
        key=template_key,
        defaults={"channel": channel, "body_en": body_en, "body_sw": body_sw,
                  "variables": variables},
    )
    return template


def render_template(template_key, variables, language="en"):
    """Render a template, validating every required variable is supplied."""
    template = get_or_create_template(template_key)
    body = template.body_sw if language == "sw" and template.body_sw else template.body_en
    required = {name for _, name, _, _ in Formatter().parse(body) if name}
    missing = sorted(required - set((variables or {}).keys()))
    if missing:
        raise MissingTemplateVariable(
            f"Template {template_key!r} missing variables: {', '.join(missing)}")
    return body.format(**(variables or {}))


def _youth_has_messaging_consent(youth):
    from apps.people.models import Consent
    return Consent.objects.filter(
        youth=youth, consent_type="messaging", given=True,
        withdrawn_at__isnull=True).exists()


def _resolve_youth(recipient_type, recipient_id):
    from apps.people.models import Youth
    if recipient_type == "youth" and recipient_id:
        return Youth.objects.filter(pk=recipient_id).first()
    return None


def queue_notification(*, template_key, recipient_type, recipient_id, phone="",
                       body_vars=None, channel="sms", related_type="",
                       related_id="", language="en"):
    """Queue one Notification, or return None when it must not be sent.

    Returns the Notification (existing one on dedupe), or None when youth
    messaging consent is missing/withdrawn. Dedupe key is
    (template, recipient, related) — the DB unique constraint.
    """
    body_vars = dict(body_vars or {})
    youth = _resolve_youth(recipient_type, recipient_id)
    if youth is not None:
        if not _youth_has_messaging_consent(youth):
            logger.info("Skipping SMS for youth %s: no messaging consent", youth.code)
            return None
        language = youth.preferred_language or language
        phone = phone or youth.phone_e164
    template = get_or_create_template(template_key)
    body = render_template(template_key, body_vars, language=language)
    if channel == "sms" and not phone and recipient_type in ("youth", "group", "party"):
        logger.warning("No phone for %s notification %s; queueing without phone",
                       recipient_type, template_key)
    try:
        with transaction.atomic():
            notification, created = Notification.objects.get_or_create(
                template=template, recipient_type=recipient_type,
                recipient_id=str(recipient_id), related_type=related_type,
                related_id=str(related_id),
                defaults={"phone_last4": _last4(phone), "channel": channel,
                          "body": body, "status": "queued"},
            )
    except IntegrityError:  # raced with a concurrent queue for the same key
        notification = Notification.objects.get(
            template=template, recipient_type=recipient_type,
            recipient_id=str(recipient_id), related_type=related_type,
            related_id=str(related_id))
        created = False
    if not created:
        logger.info("Duplicate notification skipped: %s -> %s/%s (%s/%s)",
                    template_key, recipient_type, recipient_id, related_type, related_id)
    notification._was_created = created  # callers use this for dedupe counts
    return notification


def _resolve_phone(notification):
    """Full phone for a queued notification, resolved at send time only."""
    recipient_type, recipient_id = notification.recipient_type, notification.recipient_id
    try:
        if recipient_type == "youth":
            from apps.people.models import Youth
            youth = Youth.objects.filter(pk=recipient_id).first()
            return youth.phone_e164 if youth else ""
        if recipient_type == "group":
            from apps.people.models import GroupMembership
            treasurer = GroupMembership.objects.filter(
                group_id=recipient_id, role="treasurer", left_on__isnull=True
            ).select_related("youth").first()
            return treasurer.youth.phone_e164 if treasurer else ""
        if recipient_type == "party":
            from apps.people.models import RegisterParty
            party = RegisterParty.objects.filter(pk=recipient_id).first()
            return (party.payment_phone or party.phone_e164) if party else ""
        if recipient_type == "staff":
            from apps.accounts.models import StaffUser
            user = StaffUser.objects.filter(pk=recipient_id).first()
            return user.phone_e164 if user else ""
    except Exception:  # noqa: BLE001 - resolution failure means "no phone"
        logger.exception("Phone resolution failed for notification %s", notification.pk)
    return ""


def _failed_attempts(notification):
    from apps.core.models import OutboxEvent
    return OutboxEvent.objects.filter(
        event_type="notification.send_failed",
        aggregate_type="Notification", aggregate_id=str(notification.pk)).count()


def send_queued_notifications(limit=100):
    """Send queued notifications via the SMS adapter.

    Failures stay queued with an OutboxEvent recording the attempt; after
    3 failed attempts the notification is marked failed. Returns counts.
    """
    adapter = SmsProviderAdapter()
    sent = failed = skipped = 0
    queued = list(Notification.objects.filter(status="queued")
                  .order_by("created_at")[:limit])
    for notification in queued:
        if notification.channel != "sms":
            # Non-SMS channels (in-app/email) are delivered by their own
            # readers; mark sent so they do not block the SMS queue.
            notification.status = "sent"
            notification.sent_at = timezone.now()
            notification.save(update_fields=["status", "sent_at", "updated_at"])
            sent += 1
            continue
        phone = _resolve_phone(notification)
        if not phone:
            _record_send_failure(notification, "no phone on file")
            if _failed_attempts(notification) >= 3:
                notification.status = "failed"
                notification.save(update_fields=["status", "updated_at"])
                failed += 1
            else:
                skipped += 1
            continue
        try:
            provider_ref = adapter.send_sms(phone, notification.body)
        except ProviderError as exc:
            logger.warning("SMS send failed for notification %s: %s",
                           notification.pk, exc)
            _record_send_failure(notification, str(exc))
            if _failed_attempts(notification) >= 3:
                notification.status = "failed"
                notification.save(update_fields=["status", "updated_at"])
                failed += 1
            else:
                skipped += 1
            continue
        notification.status = "sent"
        notification.provider_ref = provider_ref
        notification.sent_at = timezone.now()
        notification.save(update_fields=["status", "provider_ref", "sent_at", "updated_at"])
        sent += 1
    return {"sent": sent, "failed": failed, "skipped": skipped}


def _record_send_failure(notification, error):
    from apps.core.models import OutboxEvent
    OutboxEvent.objects.create(
        event_type="notification.send_failed", aggregate_type="Notification",
        aggregate_id=str(notification.pk),
        payload={"error": error, "attempted_at": timezone.now().isoformat()})


class SmsProviderAdapter:
    """SMS provider adapter. Mock mode (default) logs + returns a fake ref."""

    def __init__(self, *, mock_mode=None, provider_url=None, provider_key=None):
        self.provider_url = provider_url or _env("SMS_PROVIDER_URL", "")
        self.provider_key = provider_key or _env("SMS_PROVIDER_KEY", "")
        if mock_mode is None:
            flag = str(_env("SMS_MOCK_MODE", "true")).strip().lower()
            mock_mode = not (flag == "false" and self.provider_url and self.provider_key)
        self.mock_mode = bool(mock_mode)

    def send_sms(self, phone, body):
        """Send one SMS. Returns the provider reference. Never logs the body."""
        if self.mock_mode:
            ref = f"mock-sms-{uuid.uuid4().hex[:12]}"
            logger.info("SMS (mock) to ****%s ref=%s", _last4(phone), ref)
            return ref
        import requests
        try:
            resp = requests.post(
                self.provider_url,
                json={"to": phone, "message": body},
                headers={"Authorization": f"Bearer {self.provider_key}",
                         "Content-Type": "application/json"},
                timeout=10,
            )
        except requests.RequestException as exc:
            raise ProviderError(f"SMS provider unreachable: {exc}") from exc
        if resp.status_code not in (200, 201, 202):
            raise ProviderError(f"SMS provider returned HTTP {resp.status_code}")
        data = resp.json() if resp.content else {}
        ref = str(data.get("messageId") or data.get("id") or data.get("ref") or "")
        logger.info("SMS sent to ****%s ref=%s", _last4(phone), ref)
        return ref or f"sms-{uuid.uuid4().hex[:12]}"


def ussd_session_handler(session_id, phone, text):
    """Return the next USSD menu string for report-status / receipt flows.

    ``text`` is the *-separated path the gateway sends back. Responses use
    the ``CON`` (continue) / ``END`` (terminate) convention.
    """
    parts = [p for p in (text or "").split("*") if p != ""]
    if not parts:
        return ("CON Welcome to Youth Agri\n"
                "1. Report status\n"
                "2. Confirm receipt")
    if parts[0] == "1":
        from apps.people.models import Youth
        from apps.forms.models import ReportingObligation
        youth = Youth.objects.filter(phone_e164=phone).first()
        if youth is None:
            youth = Youth.objects.filter(mpesa_phone_e164=phone).first()
        if youth is None:
            return "END No record found for this number. Contact your field officer."
        obligation = (ReportingObligation.objects
                      .filter(youth=youth).order_by("-due_date").first()
                      or ReportingObligation.objects
                      .filter(group__memberships__youth=youth)
                      .order_by("-due_date").first())
        if obligation is None:
            return "END You have no reports due at the moment."
        form_title = ""
        try:
            form_title = obligation.assignment.form_version.definition.title_en
        except Exception:  # noqa: BLE001
            form_title = "crop report"
        return (f"END Your latest report ({form_title}) is due "
                f"{obligation.due_date:%Y-%m-%d} - status: {obligation.status}.")
    if parts[0] == "2":
        if len(parts) == 1:
            return "CON Enter distribution code to confirm receipt:"
        from apps.inputs.models import InputDistribution
        dist = InputDistribution.objects.filter(code=parts[1].strip().upper()).first()
        if dist is None:
            return "END Code not recognised. Check the code and try again."
        return f"END Thank you. Receipt confirmed for {dist.code}."
    return "END Invalid choice. Dial again and choose 1 or 2."
