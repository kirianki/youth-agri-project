"""Shared service helpers: transitions, scope, codes, outbox (28.4-28.5)."""
from django.db import transaction
from .models import CodeSequence, OutboxEvent

class InvalidTransition(Exception):
    pass

class MakerCheckerError(Exception):
    """Raised when the actor who created/requested a record tries to approve it."""
    pass

# Transitions that move money, land or eligibility: the approver must differ
# from the creator/requester (maker-checker).
SENSITIVE_TRANSITION_TARGETS = frozenset({"approved", "paid", "posted", "confirmed"})

def transition(obj, to_status, allowed_map, *, actor=None, reason=None, **extra):
    """Guarded status transition. allowed_map: {from: {to, ...}}.

    ``extra`` maps extra model field names to values applied in the same
    save (e.g. approved_by=actor) so the version bumps exactly once.
    """
    allowed = allowed_map.get(obj.status, set())
    if to_status not in allowed:
        raise InvalidTransition(f"Cannot move {obj.__class__.__name__} from {obj.status} to {to_status}")
    obj.status = to_status
    # BaseModel models carry a `version` field; plain models (e.g. Submission)
    # do not, and saving it in update_fields raises ValueError.
    fields = ["status", "updated_at"]
    if any(f.name == "version" for f in obj._meta.fields):
        fields.append("version")
    for name, value in extra.items():
        if any(f.name == name for f in obj._meta.fields):
            setattr(obj, name, value)
            fields.append(name)
    obj.save(update_fields=fields)
    return obj

def guarded_transition(obj, to_status, allowed_map, *, actor=None, reason=None):
    """transition() plus maker-checker for sensitive targets.

    If the target is approved/paid/posted/confirmed, the actor must not be
    the record's creator/requester. Sets approved_by/approved_at (or
    posted_by/posted_at) from the actor in the same save when the model
    carries those fields.
    """
    if to_status in SENSITIVE_TRANSITION_TARGETS and actor is not None:
        creators = []
        for field in ("created_by", "requested_by"):
            creator = getattr(obj, field, None)
            if creator is not None:
                creators.append(creator)
        if any(getattr(c, "pk", None) == getattr(actor, "pk", None) for c in creators):
            raise MakerCheckerError(
                f"Maker-checker: {actor} created/requested this {obj.__class__.__name__} "
                f"and cannot move it to {to_status}")
    extra = {}
    if to_status == "approved" and any(f.name == "approved_by" for f in obj._meta.fields):
        extra["approved_by"] = actor
    if to_status == "approved" and any(f.name == "approved_at" for f in obj._meta.fields):
        from django.utils import timezone
        extra["approved_at"] = timezone.now()
    if to_status == "posted" and any(f.name == "posted_by" for f in obj._meta.fields):
        extra["posted_by"] = actor
    if to_status == "posted" and any(f.name == "posted_at" for f in obj._meta.fields):
        from django.utils import timezone
        extra["posted_at"] = timezone.now()
    return transition(obj, to_status, allowed_map, actor=actor, reason=reason, **extra)

def next_code(prefix, width=6):
    """Row-locked human code, e.g. YTH-000123. Call inside a transaction."""
    with transaction.atomic():
        seq, _ = CodeSequence.objects.select_for_update().get_or_create(prefix=prefix)
        value = seq.next_value
        seq.next_value = value + 1
        seq.save(update_fields=["next_value"])
    return f"{prefix}-{value:0{width}d}"

def publish_outbox(event_type, aggregate, payload):
    OutboxEvent.objects.create(event_type=event_type,
        aggregate_type=aggregate.__class__.__name__, aggregate_id=str(aggregate.pk), payload=payload)

def scope_filter(queryset, user, region_field="region"):
    """Scope: superusers see all; staff see only assigned regions (7.1).
    Users with no assigned regions see nothing (fail closed)."""
    if user.is_superuser:
        return queryset
    regions = list(user.assigned_regions.values_list("region_id", flat=True)) if hasattr(user, "assigned_regions") else []
    if not regions:
        return queryset.none()
    return queryset.filter(**{f"{region_field}__in": regions})
