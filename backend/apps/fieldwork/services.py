"""Field visits, issues and escalation (notify the PM via the outbox)."""
from django.db import transaction
from django.utils import timezone

from apps.core.services import publish_outbox, transition

VISIT_MAP = {
    "planned": {"done", "missed", "cancelled"},
    "done": set(),
    "missed": {"done"},
    "cancelled": set(),
}
ISSUE_MAP = {
    "open": {"in_progress", "resolved", "closed"},
    "in_progress": {"resolved", "closed"},
    "resolved": {"closed", "open"},
    "closed": set(),
}


def log_visit(*, region, officer, planned_on, group=None, youth=None,
              plot_allocation=None, visit_type="routine", findings="", actor=None):
    """Record a completed field visit."""
    from .models import FieldVisit
    from apps.core.services import next_code

    with transaction.atomic():
        visit = FieldVisit.objects.create(
            code=next_code("VST"), region=region, officer=officer, group=group,
            youth=youth, plot_allocation=plot_allocation, planned_on=planned_on,
            visited_at=timezone.now(), visit_type=visit_type, status="done",
            findings=findings, created_by=actor)
    return visit


def raise_issue(*, region, category, description, owner, severity="medium",
                group=None, youth=None, plot_allocation=None, due_date=None, actor=None):
    """Open an issue; critical/high issues escalate to the PM via outbox."""
    from .models import Issue

    with transaction.atomic():
        issue = Issue.objects.create(
            region=region, category=category, description=description, owner=owner,
            severity=severity, group=group, youth=youth,
            plot_allocation=plot_allocation, due_date=due_date, created_by=actor)
        if severity in ("high", "critical"):
            publish_outbox("issue.escalated", issue, {
                "issue_id": str(issue.id), "severity": severity,
                "region_id": str(region.id), "category": category,
            })
    return issue


def resolve_issue(issue, actor, resolution):
    """Resolve an issue (open/in_progress -> resolved)."""
    with transaction.atomic():
        transition(issue, "resolved", ISSUE_MAP, actor=actor)
        issue.resolution = resolution
        issue.resolved_at = timezone.now()
        issue.save(update_fields=["resolution", "resolved_at", "updated_at", "version"])
    return issue


def escalate_issue(issue, actor, action_taken, cost=None, follow_up_on=None):
    """Escalate an issue: record an Intervention and notify the PM."""
    from .models import Intervention

    with transaction.atomic():
        intervention = Intervention.objects.create(
            issue=issue, action_taken=action_taken, done_by=actor,
            cost=cost, follow_up_on=follow_up_on, created_by=actor)
        if issue.status == "open":
            transition(issue, "in_progress", ISSUE_MAP, actor=actor)
        publish_outbox("issue.escalated", issue, {
            "issue_id": str(issue.id), "severity": issue.severity,
            "region_id": str(issue.region_id),
            "intervention_id": str(intervention.id),
        })
    return intervention
