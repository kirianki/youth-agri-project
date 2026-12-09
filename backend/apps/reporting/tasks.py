"""Reporting background jobs (design §40): AI drafts and indicator snapshots.

Both are idempotent and safe to re-run. AI drafts are generated through
generate_report_draft, which locks system figures first — the AI writes
narrative only and the draft fails closed on any adapter error.
"""
from celery import shared_task


@shared_task
def noop_task():
    return "ok"


@shared_task
def ai_report_draft(report_type, period_start, period_end, region_id=None,
                    prepared_by_id=None):
    """Generate one AI-assisted report draft as a background job."""
    from django.contrib.auth import get_user_model

    from apps.geography.models import Region
    from .services import generate_report_draft

    region = Region.objects.filter(pk=region_id).first() if region_id else None
    prepared_by = get_user_model().objects.filter(pk=prepared_by_id).first()
    if prepared_by is None:
        return {"drafted": False, "reason": "prepared_by_not_found"}
    draft = generate_report_draft(
        report_type=report_type, period_start=period_start,
        period_end=period_end, region=region, prepared_by=prepared_by)
    return {"drafted": True, "draft_id": str(draft.pk), "status": draft.status}


@shared_task
def indicator_snapshot():
    """Nightly indicator computation per region/season (design §40)."""
    from apps.geography.models import Region
    from apps.seasons.models import Season
    from .models import Indicator
    from .services import compute_indicator_values

    computed = 0
    for indicator in Indicator.objects.all():
        for region in Region.objects.filter(is_active=True):
            compute_indicator_values(indicator, region=region)
            computed += 1
        # Project-wide (no region) value as well.
        compute_indicator_values(indicator, region=None)
        computed += 1
    return {"computed": computed, "indicators": Indicator.objects.count(),
            "seasons": Season.objects.count()}
