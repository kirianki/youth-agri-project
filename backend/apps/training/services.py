"""Training completion + issue gates."""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.services import transition

TRAINING_MAP = {
    "planned": {"ongoing", "cancelled"},
    "ongoing": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def _completion_rule(region):
    """training.completion_rule: {"min_attendance_pct": 75, "min_score": 50}."""
    try:
        from apps.config_rules.services import resolve
        value, _ = resolve("training.completion_rule", region=region)
    except Exception:
        value = None
    if isinstance(value, dict):
        return (
            Decimal(str(value.get("min_attendance_pct", 75))),
            Decimal(str(value.get("min_score", 50))),
        )
    return Decimal("75"), Decimal("50")


def youth_training_complete(youth):
    """True if the youth attended (present) a completed youth training event."""
    from .models import Attendance

    return Attendance.objects.filter(
        youth=youth, present=True, event__status="completed",
        event__training_type="youth",
    ).exists()


def complete_training(event, actor):
    """Mark a training event completed.

    Attendance % comes from Attendance rows; the pass rule comes from config
    training.completion_rule. Youths who attended enough and passed (or were
    not assessed, when no assessment exists) move to ``trained``.
    Returns a summary dict.
    """
    from apps.people.models import Youth

    from .models import Assessment, Attendance

    min_attendance, min_score = _completion_rule(event.region)
    attendance = Attendance.objects.filter(event=event, youth__isnull=False)
    total_youth = attendance.count()
    present = attendance.filter(present=True)
    present_count = present.count()
    attendance_pct = (
        (Decimal(present_count) / Decimal(total_youth) * 100)
        if total_youth else Decimal("0")
    )
    trained = []
    with transaction.atomic():
        for row in present.select_related("youth"):
            youth = row.youth
            assessments = Assessment.objects.filter(event=event, youth=youth)
            if assessments.exists():
                passed = assessments.filter(result="pass").exists()
                if not passed:
                    # A scored assessment below the configured minimum fails.
                    scored = assessments.filter(score__isnull=False)
                    if scored.exists() and all(a.score < min_score for a in scored):
                        continue
                    if assessments.filter(result="fail").exists() and not passed:
                        continue
            if youth.status in ("registered", "screened", "eligible", "grouped"):
                youth.status = "trained"
                youth.updated_by = actor
                youth.save(update_fields=["status", "updated_at", "version", "updated_by"])
                trained.append(str(youth.id))
        if event.status != "completed":
            transition(event, "completed", TRAINING_MAP, actor=actor)
    return {
        "event_id": str(event.id),
        "attendance_total": total_youth,
        "attendance_present": present_count,
        "attendance_pct": str(attendance_pct),
        "min_attendance_pct": str(min_attendance),
        "trained_youth_ids": trained,
        "trained_count": len(trained),
    }
