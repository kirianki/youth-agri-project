from django.db import transaction
from apps.core.services import next_code
from .models import Youth, Group
def register_youth(*, region, first_name, last_name, phone_e164, created_by=None, **extra):
    with transaction.atomic():
        youth = Youth.objects.create(code=next_code("YTH"), region=region, first_name=first_name,
            last_name=last_name, phone_e164=phone_e164, created_by=created_by, **extra)
    return youth
def create_group(*, region, name, target_size=10, created_by=None):
    with transaction.atomic():
        return Group.objects.create(code=next_code(f"GRP-{region.code}"), region=region, name=name,
            target_size=target_size, created_by=created_by)


class EligibilityError(ValueError):
    pass


def run_eligibility(youth, criteria, checked_by):
    """Create EligibilityCheck rows for one youth.

    ``criteria``: list of {criterion_key, result, evidence_note,
    waiver_approved_by?}. result "waived" requires a waiver approver
    (enforced by the model check constraint). Youth becomes eligible when
    every check passes or is waived, ineligible on any fail.
    """
    from django.utils import timezone

    from .models import EligibilityCheck

    checks = []
    with transaction.atomic():
        for item in criteria:
            result = item.get("result")
            waiver_by = item.get("waiver_approved_by")
            if result == "waived" and waiver_by is None:
                raise EligibilityError(
                    f"Criterion {item.get('criterion_key')}: a waiver needs a waiver_approved_by")
            checks.append(EligibilityCheck.objects.create(
                youth=youth, criterion_key=item.get("criterion_key"),
                result=result, evidence_note=item.get("evidence_note", ""),
                checked_by=checked_by, waiver_approved_by=waiver_by))
        if any(c.result == "fail" for c in checks):
            youth.status = "ineligible"
        elif checks and all(c.result in ("pass", "waived") for c in checks):
            youth.status = "eligible"
        youth.save(update_fields=["status", "updated_at", "version"])
    return checks


def add_group_membership(group, youth, role="member", added_by=None):
    """Add a youth to a group.

    One-active-membership rule: a youth may hold only one active membership
    at a time (the DB also enforces one active membership per youth+group
    and one active officer per role).
    """
    from .models import GroupMembership

    with transaction.atomic():
        existing = GroupMembership.objects.filter(youth=youth, left_on__isnull=True).exclude(group=group)
        if existing.exists():
            raise EligibilityError(
                f"Youth {youth.code} already has an active membership in another group")
        membership, _ = GroupMembership.objects.get_or_create(
            group=group, youth=youth, left_on__isnull=True,
            defaults={"role": role, "created_by": added_by})
        if membership.role != role:
            membership.role = role
            membership.save(update_fields=["role", "updated_at", "version"])
        return membership


def remove_group_membership(membership, removed_by=None):
    """End a membership (sets left_on; never deletes the row)."""
    from django.utils import timezone

    if membership.left_on is not None:
        return membership
    membership.left_on = timezone.now().date()
    membership.save(update_fields=["left_on", "updated_at", "version"])
    return membership
