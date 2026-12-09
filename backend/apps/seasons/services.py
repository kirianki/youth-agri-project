"""Season-crop calendar expansion: CropCalendarEntry rows from GrowthStage
typical_days_from_planting (idempotent)."""
from datetime import timedelta

from django.db import transaction

from .models import CropCalendarEntry


def expand_season_crop_calendar(season_crop, planting_date=None):
    """Create one CropCalendarEntry per growth stage of the crop.

    expected_start = planting_date + typical_days_from_planting;
    expected_end = day before the next stage starts (or +6 days for the
    last stage). Re-running is a no-op for stages already expanded.
    """
    planting_date = planting_date or season_crop.planting_window_start
    if planting_date is None:
        raise ValueError("No planting date: pass planting_date or set planting_window_start")
    stages = list(
        season_crop.crop.growth_stages.filter(typical_days_from_planting__isnull=False)
        .order_by("sequence")
    )
    created = 0
    with transaction.atomic():
        for i, stage in enumerate(stages):
            start = planting_date + timedelta(days=stage.typical_days_from_planting)
            if i + 1 < len(stages):
                nxt = stages[i + 1]
                end = planting_date + timedelta(days=nxt.typical_days_from_planting - 1)
            else:
                end = start + timedelta(days=6)
            _, was_created = CropCalendarEntry.objects.get_or_create(
                season_crop=season_crop, growth_stage=stage,
                defaults={"expected_start": start, "expected_end": end},
            )
            created += 1 if was_created else 0
    return {"created": created, "stages": len(stages)}
