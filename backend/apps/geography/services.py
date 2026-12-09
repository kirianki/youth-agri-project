"""Project/region summary helpers (used by the region dashboard)."""
from django.db.models import Count, Sum


def region_summary(region):
    """Counts by status for one region: youths, groups, plots, lots, issues."""
    from apps.fieldwork.models import Issue
    from apps.harvest.models import HarvestLot
    from apps.land.models import Plot, PlotAllocation
    from apps.people.models import Group, Youth

    return {
        "region_id": str(region.id),
        "region": region.name,
        "code": region.code,
        "youths_by_status": dict(
            Youth.objects.filter(region=region).values("status").annotate(n=Count("id")).values_list("status", "n")
        ),
        "youths_total": Youth.objects.filter(region=region).count(),
        "groups_by_status": dict(
            Group.objects.filter(region=region).values("status").annotate(n=Count("id")).values_list("status", "n")
        ),
        "groups_total": Group.objects.filter(region=region).count(),
        "plots_by_status": dict(
            Plot.objects.filter(region=region).values("status").annotate(n=Count("id")).values_list("status", "n")
        ),
        "allocations_active": PlotAllocation.objects.filter(region=region, status="active").count(),
        "harvest_lots_by_status": dict(
            HarvestLot.objects.filter(region=region).values("status").annotate(n=Count("id")).values_list("status", "n")
        ),
        "open_issues": Issue.objects.filter(region=region, status__in=["open", "in_progress"]).count(),
        "issues_by_severity": dict(
            Issue.objects.filter(region=region, status__in=["open", "in_progress"])
            .values("severity").annotate(n=Count("id")).values_list("severity", "n")
        ),
    }


def project_summary(project):
    """Per-region summaries for a whole project."""
    from .models import Region

    return {
        "project_id": str(project.id),
        "project": project.name,
        "regions": [region_summary(r) for r in Region.objects.filter(project=project, is_deleted=False)],
    }
