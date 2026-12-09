"""PM next-due panel (14): one payload — next report due, overdue, tasks,
blocked, approvals waiting, leases expiring, low stock, failed payments."""
from django.utils import timezone
def pm_dashboard(*, user):
    from apps.forms.models import ReportingObligation
    from apps.projects.models import Task, Risk, CalendarEvent
    today = timezone.now().date()
    # Count from the unsliced queryset first: Django forbids filtering a
    # queryset once a slice has been taken (used to raise TypeError here).
    obligations_qs = ReportingObligation.objects.filter(status__in=["due", "overdue"]).order_by("due_date")
    overdue_count = obligations_qs.filter(status="overdue").count()
    obligations = obligations_qs[:20]
    return {
        "next_report_due": list(obligations.values("id", "due_date", "status", "region_id"))[:10],
        "overdue_obligations": overdue_count,
        "tasks_due_this_week": Task.objects.filter(status__in=["todo", "in_progress"], due_date__lte=today).count(),
        "blocked_tasks": Task.objects.filter(status="blocked").count(),
        "open_risks": Risk.objects.filter(status__in=["open", "occurred"]).count(),
        "upcoming_events": list(CalendarEvent.objects.filter(starts_at__date__gte=today).order_by("starts_at").values("id", "title", "event_type", "starts_at")[:10]),
    }


# Guarded transition maps.
WORKPLAN_TRANSITIONS = {
    "not_started": {"in_progress", "cancelled"},
    "in_progress": {"blocked", "done", "cancelled"},
    "blocked": {"in_progress", "cancelled"},
    "done": set(),
    "cancelled": set(),
}
TASK_TRANSITIONS = {
    "todo": {"in_progress", "blocked", "cancelled"},
    "in_progress": {"blocked", "done", "cancelled"},
    "blocked": {"in_progress", "todo", "cancelled"},
    "done": set(),
    "cancelled": set(),
}
MILESTONE_TRANSITIONS = {
    "upcoming": {"achieved", "missed"},
    "achieved": set(),
    "missed": {"achieved"},
}
RISK_TRANSITIONS = {
    "open": {"monitoring", "closed", "occurred"},
    "monitoring": {"open", "closed", "occurred"},
    "closed": set(),
    "occurred": {"closed"},
}


def region_dashboard(region, *, user=None):
    """GET /staff/dashboard/region/{id}/: completeness, stock, issues, budget."""
    from django.db.models import Sum
    from apps.accounting.models import BudgetLine
    from apps.fieldwork.models import Issue
    from apps.geography.services import region_summary
    from apps.inputs.models import StockBalance
    from apps.people.models import Youth

    summary = region_summary(region)
    stock = list(
        StockBalance.objects.filter(store__region=region)
        .values("item__code", "item__name")
        .annotate(on_hand=Sum("quantity_on_hand"))
        .order_by("item__name")
    )
    budget_total = BudgetLine.objects.filter(region=region).aggregate(total=Sum("amount"))["total"] or 0
    youths = Youth.objects.filter(region=region)
    trained = youths.filter(status__in=["trained", "grouped", "allocated", "active", "harvested", "settled"]).count()
    return {
        **summary,
        "completeness": {
            "youths_total": youths.count(),
            "youths_trained_or_beyond": trained,
            "youths_eligible": youths.filter(status="eligible").count(),
            "groups_active": summary["groups_by_status"].get("active", 0),
            "allocations_active": summary["allocations_active"],
        },
        "stock": [{"item_code": s["item__code"], "item_name": s["item__name"],
                   "on_hand": str(s["on_hand"])} for s in stock],
        "issues": {
            "open": Issue.objects.filter(region=region, status="open").count(),
            "in_progress": Issue.objects.filter(region=region, status="in_progress").count(),
            "by_severity": summary["issues_by_severity"],
        },
        "budget": {"budget_lines_total": str(budget_total)},
    }
