"""Offline sync (design §35): batch submission intake with idempotency.

Submissions are append-only. A conflicting resubmit (same client UUID,
different payload hash) is rejected with 409 and never overwrites the
stored row — server wins on money/weights/eligibility because the stored
submission is the record; a correction arrives as a new submission that
supersedes the old one.

Clock skew: the device's ``device_created_at`` is stored as evidence, but
the server's ``received_at`` is authoritative. Lateness is computed from
``observed_on`` against the obligation due date (config key
``reporting.lateness_basis``, default ``observed_on``).
"""
import hashlib
import json
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.forms.models import (
    FormVersion, ReportingObligation, Submission, SubmissionAnswer,
)
from apps.forms.services import required_photo_keys, validate_submission_answers
from .models import IdempotencyKey, SyncBatch


class SubmissionRejected(Exception):
    """Plain-language rejection of one sync item (no silent drops)."""

    def __init__(self, reason, errors=None):
        super().__init__(reason)
        self.reason = reason
        self.errors = errors or {}


class DuplicateSubmission(Exception):
    """Same client UUID already stored with a different payload hash."""

    def __init__(self, submission):
        super().__init__("A submission with this id already exists with different content.")
        self.submission = submission


def compute_payload_hash(payload):
    """Canonical sha256 of a payload dict (sorted keys, stable separators)."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_date(value, field="observed_on"):
    if value is None:
        raise SubmissionRejected(f"'{field}' is required.")
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise SubmissionRejected(f"'{field}' must be a date (YYYY-MM-DD).")


def _parse_datetime(value):
    if value is None:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def _answers_to_rows(submission, form_version, answers):
    """Persist validated answers, typed per question."""
    questions = {q.get("key"): q for q in _iter_questions(form_version)}
    rows = []
    for key, value in (answers or {}).items():
        question = questions.get(key)
        qtype = (question or {}).get("type", "text")
        row = SubmissionAnswer(submission=submission, question_key=key)
        if qtype in ("number", "decimal", "calculated"):
            try:
                row.value_number = Decimal(str(value))
            except (InvalidOperation, ValueError, TypeError):
                row.value_text = str(value)
        elif qtype == "boolean":
            row.value_json = bool(value)
        elif qtype == "multi_choice":
            row.value_json = list(value) if isinstance(value, list) else [value]
        elif qtype == "gps":
            if isinstance(value, dict):
                row.value_json = value
                row.value_text = f"{value.get('lat')}, {value.get('lng')}"
            else:
                row.value_text = str(value)
        elif qtype == "date":
            try:
                row.value_date = date.fromisoformat(str(value)[:10])
            except ValueError:
                row.value_text = str(value)
        else:
            row.value_text = str(value) if not isinstance(value, dict) else json.dumps(value)
            if isinstance(value, dict):
                row.value_json = value
        rows.append(row)
    if rows:
        SubmissionAnswer.objects.bulk_create(rows)
    return rows


def _iter_questions(form_version):
    from apps.forms.services import iter_schema_questions
    return iter_schema_questions(form_version.schema or {})


def _resolve_owner_from_payload(payload):
    """Staff field-mode: resolve explicit group/youth refs (code or UUID)."""
    from apps.people.models import Group, Youth
    group = youth = None
    region = None
    group_ref = payload.get("group")
    youth_ref = payload.get("youth")
    if group_ref:
        try:
            group = Group.objects.get(pk=group_ref)
        except (Group.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            group = Group.objects.filter(code=str(group_ref)).first()
        if group is None:
            raise SubmissionRejected(f"Unknown group '{group_ref}'.")
    if youth_ref:
        try:
            youth = Youth.objects.get(pk=youth_ref)
        except (Youth.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            youth = Youth.objects.filter(code=str(youth_ref)).first()
        if youth is None:
            raise SubmissionRejected(f"Unknown youth '{youth_ref}'.")
    if group is not None:
        region = group.region
    elif youth is not None:
        region = youth.region
    return group, youth, region


def _check_obligation_ownership(credential, obligation):
    """True when the credential may submit against this obligation."""
    if credential is None:
        return True  # Staff field-mode: staff scope is enforced elsewhere.
    if credential.owner_type == "group":
        return obligation.group_id == credential.group_id
    youth = credential.youth
    if obligation.youth_id == credential.youth_id:
        return True
    if obligation.group_id:
        from apps.people.models import GroupMembership
        return GroupMembership.objects.filter(
            group_id=obligation.group_id, youth=youth, left_on__isnull=True).exists()
    return False


def _submission_answers_dict(submission):
    out = {}
    for row in submission.answers.all():
        if row.value_json is not None:
            out[row.question_key] = row.value_json
        elif row.value_number is not None:
            out[row.question_key] = row.value_number
        elif row.value_date is not None:
            out[row.question_key] = row.value_date
        else:
            out[row.question_key] = row.value_text
    return out


@transaction.atomic
def create_submission_from_payload(credential, payload, *, channel="app",
                                   submitted_by_staff=None):
    """Validate and store one submission payload; idempotent by client UUID.

    Returns ``(submission, was_created)``. A duplicate UUID with the same
    payload hash returns the existing submission with ``was_created=False``;
    the same UUID with a different hash raises :class:`DuplicateSubmission`
    (HTTP 409). Answer/schema problems raise :class:`SubmissionRejected`
    with per-question ``errors``; unknown/retired form versions and
    ownership mismatches raise :class:`SubmissionRejected` too.
    """
    if not isinstance(payload, dict):
        raise SubmissionRejected("Submission payload must be an object.")
    raw_id = payload.get("id")
    if not raw_id:
        raise SubmissionRejected("'id' (client UUID) is required.")
    try:
        client_id = uuid.UUID(str(raw_id))
    except ValueError:
        raise SubmissionRejected("'id' must be a valid UUID.")
    payload_hash = compute_payload_hash(payload)

    existing = Submission.objects.filter(pk=client_id).first()
    if existing is not None:
        if existing.client_payload_hash == payload_hash:
            return existing, False
        raise DuplicateSubmission(existing)

    form_ref = payload.get("form_version") or payload.get("form_version_id")
    if isinstance(form_ref, dict):
        form_ref = form_ref.get("id")
    form_version = None
    if form_ref:
        try:
            form_version = FormVersion.objects.select_related("definition").get(pk=form_ref)
        except (FormVersion.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            form_version = None
    if form_version is None:
        raise SubmissionRejected(f"Unknown form version '{form_ref}'.")
    if form_version.status == "retired":
        raise SubmissionRejected("This form version is retired and no longer accepts submissions.")
    if form_version.status != "published":
        raise SubmissionRejected("This form version is not published yet.")

    obligation = None
    obligation_ref = payload.get("obligation") or payload.get("obligation_id")
    if obligation_ref:
        try:
            obligation = ReportingObligation.objects.select_related("group", "youth", "region").get(pk=obligation_ref)
        except (ReportingObligation.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            raise SubmissionRejected(f"Unknown obligation '{obligation_ref}'.")
        if not _check_obligation_ownership(credential, obligation):
            raise SubmissionRejected("This obligation does not belong to your credential.")

    answers = payload.get("answers") or {}
    if isinstance(answers, list):  # Accept [{question_key, value}, ...] too.
        answers = {a.get("question_key") or a.get("key"): a.get("value")
                   for a in answers if isinstance(a, dict)}
    if not isinstance(answers, dict):
        raise SubmissionRejected("'answers' must be an object keyed by question key.")
    try:
        missing_photos = validate_submission_answers(form_version, answers)
    except ValidationError as exc:
        detail = exc.detail
        errors = {k: [str(m) for m in v] if isinstance(v, list) else [str(v)]
                  for k, v in detail.items()} if isinstance(detail, dict) else {"answers": [str(detail)]}
        raise SubmissionRejected("Some answers are invalid. Check each question and try again.", errors) from exc

    group = youth = region = None
    if credential is not None:
        if credential.owner_type == "group":
            group = credential.group
        else:
            youth = credential.youth
        region = (group.region if group is not None else youth.region)
        payload_group = payload.get("group")
        payload_youth = payload.get("youth")
        if payload_group and group is not None and str(payload_group) not in (str(group.pk), group.code):
            raise SubmissionRejected("The submission group does not match your credential.")
        if payload_youth and youth is not None and str(payload_youth) not in (str(youth.pk), youth.code):
            raise SubmissionRejected("The submission youth does not match your credential.")
        if obligation is not None:
            region = obligation.region
            if obligation.group_id and group is None:
                group = obligation.group
            if obligation.youth_id and youth is None:
                youth = obligation.youth
    else:
        group, youth, region = _resolve_owner_from_payload(payload)
        if obligation is not None:
            region = obligation.region
            group = group or obligation.group
            youth = youth or obligation.youth
    if region is None:
        raise SubmissionRejected("Could not determine the region for this submission.")

    observed_on = _parse_date(payload.get("observed_on"))
    device_created_at = _parse_datetime(payload.get("device_created_at"))
    gps = payload.get("gps") or {}
    status = "received_media_pending" if missing_photos else "received"
    submission = Submission.objects.create(
        id=client_id,
        form_version=form_version,
        obligation=obligation,
        group=group,
        youth=youth,
        region=region,
        season_crop=obligation.season_crop if obligation else None,
        plot_allocation=obligation.plot_allocation if obligation else None,
        channel=payload.get("channel") or channel,
        status=status,
        observed_on=observed_on,
        device_created_at=device_created_at,
        received_at=timezone.now(),
        submitted_by_credential=credential,
        submitted_by_staff=submitted_by_staff,
        gps_lat=gps.get("lat") if isinstance(gps, dict) else None,
        gps_lng=gps.get("lng") if isinstance(gps, dict) else None,
        gps_accuracy_m=gps.get("accuracy_m") if isinstance(gps, dict) else None,
        client_payload_hash=payload_hash,
    )
    _answers_to_rows(submission, form_version, answers)
    if obligation is not None:
        obligation.submission = submission
        # Only mark the obligation submitted once the submission is fully
        # received; when photos are still pending the obligation stays open
        # until the media upload completes it.
        if status == "received":
            obligation.status = "submitted"
        obligation.save(update_fields=["submission", "status", "updated_at"])
    IdempotencyKey.objects.get_or_create(
        key=f"youth-submission:{client_id}",
        defaults={"actor_type": "youth" if credential is not None else "staff",
                  "actor_id": str(credential.pk) if credential is not None else str(submitted_by_staff.pk) if submitted_by_staff else "",
                  "endpoint": "POST /api/v1/youth/submissions/",
                  "response_status": 201,
                  "response_body": {"submission_id": str(submission.pk), "status": status,
                                    "payload_hash": payload_hash}},
    )
    return submission, True


def _lateness(obligation, observed_on):
    """True when observed after the obligation due date (lateness basis)."""
    if obligation is None or observed_on is None:
        return False
    try:
        from apps.config_rules.services import resolve
        basis, _ = resolve("reporting.lateness_basis", region=obligation.region,
                           group=obligation.group)
    except Exception:
        basis = None
    basis = basis or "observed_on"
    # Only "observed_on" is currently supported; any other configured basis
    # falls back to it rather than inventing a different clock.
    return observed_on > obligation.due_date


def _process_items(*, credential, items, channel, submitted_by_staff=None):
    accepted, rejected = [], []
    for item in items or []:
        client_id = str(item.get("id")) if isinstance(item, dict) else None
        try:
            submission, _ = create_submission_from_payload(
                credential, item, channel=channel, submitted_by_staff=submitted_by_staff)
            accepted.append({
                "client_id": client_id,
                "submission_id": str(submission.pk),
                "status": submission.status,
                "late": _lateness(submission.obligation, submission.observed_on),
            })
        except DuplicateSubmission as exc:
            rejected.append({
                "client_id": client_id,
                "reason": "A submission with this id already exists with different content. "
                          "Send a new submission that supersedes it instead of resending this id.",
                "errors": {},
            })
        except SubmissionRejected as exc:
            rejected.append({
                "client_id": client_id,
                "reason": exc.reason,
                "errors": exc.errors,
            })
    return accepted, rejected


def process_sync_batch(*, credential, device, items):
    """Process one offline batch from a youth credential.

    ``device`` is a ``Device`` (or its UUID — a row is created for the
    credential). Every item is validated and either accepted or rejected
    with a plain-language reason; nothing is silently dropped. Returns a
    summary dict and records a :class:`SyncBatch` row.
    """
    from apps.accounts.models import Device
    if device is None:
        raise ValueError("device is required.")
    if isinstance(device, (str, uuid.UUID)):
        device, _ = Device.objects.get_or_create(
            device_uuid=uuid.UUID(str(device)), credential=credential)
    items = list(items or [])
    accepted, rejected = _process_items(credential=credential, items=items, channel="app")
    batch = SyncBatch.objects.create(
        device=device,
        item_count=len(items),
        accepted_count=len(accepted),
        rejected_count=len(rejected),
        payload_hash=compute_payload_hash({"items": items}),
    )
    return {
        "batch_id": str(batch.pk),
        "item_count": batch.item_count,
        "accepted_count": batch.accepted_count,
        "rejected_count": batch.rejected_count,
        "payload_hash": batch.payload_hash,
        "accepted": accepted,
        "rejected": rejected,
    }


def process_staff_sync_batch(*, staff_user, device, items):
    """Staff field-mode sync: same code path as youth batches.

    Items carry explicit ``group``/``youth`` refs (code or UUID) and are
    stored with ``channel="staff_web"`` and ``submitted_by_staff`` set.
    Money/weights/eligibility conflicts are still server-wins: a duplicate
    UUID with different content is rejected, never overwritten.
    """
    from apps.accounts.models import Device
    if device is None:
        raise ValueError("device is required.")
    if isinstance(device, (str, uuid.UUID)):
        device, _ = Device.objects.get_or_create(
            device_uuid=uuid.UUID(str(device)), staff=staff_user)
    items = list(items or [])
    accepted, rejected = _process_items(
        credential=None, items=items, channel="staff_web", submitted_by_staff=staff_user)
    batch = SyncBatch.objects.create(
        device=device,
        item_count=len(items),
        accepted_count=len(accepted),
        rejected_count=len(rejected),
        payload_hash=compute_payload_hash({"items": items}),
    )
    return {
        "batch_id": str(batch.pk),
        "item_count": batch.item_count,
        "accepted_count": batch.accepted_count,
        "rejected_count": batch.rejected_count,
        "payload_hash": batch.payload_hash,
        "accepted": accepted,
        "rejected": rejected,
    }
