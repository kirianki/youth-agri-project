from django.db import models
from apps.core.models import BaseModel
class Crop(BaseModel):
    name = models.CharField(max_length=100); code = models.CharField(max_length=30, unique=True)
    unit = models.CharField(max_length=20, default="kg"); is_active = models.BooleanField(default=True)
    def __str__(self): return self.name
class Season(BaseModel):
    project = models.ForeignKey("geography.Project", on_delete=models.PROTECT, related_name="seasons")
    name = models.CharField(max_length=100); starts_on = models.DateField(); ends_on = models.DateField()
    status = models.CharField(max_length=20, choices=[("planned","Planned"),("active","Active"),("closed","Closed")], default="planned", db_index=True)
class SeasonCrop(BaseModel):
    season = models.ForeignKey(Season, on_delete=models.PROTECT, related_name="season_crops")
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT)
    planting_window_start = models.DateField(null=True, blank=True); planting_window_end = models.DateField(null=True, blank=True)
    expected_harvest_start = models.DateField(null=True, blank=True); expected_harvest_end = models.DateField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "crop", "region"], name="uq_season_crop_region")]
class GrowthStage(BaseModel):
    crop = models.ForeignKey(Crop, on_delete=models.PROTECT, related_name="growth_stages")
    name = models.CharField(max_length=100); sequence = models.PositiveIntegerField()
    typical_days_from_planting = models.PositiveIntegerField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["crop", "sequence"], name="uq_growth_stage_seq")]
class CropCalendarEntry(BaseModel):
    season_crop = models.ForeignKey(SeasonCrop, on_delete=models.PROTECT, related_name="calendar_entries")
    growth_stage = models.ForeignKey(GrowthStage, on_delete=models.PROTECT)
    expected_start = models.DateField(); expected_end = models.DateField()
    guidance_text_en = models.TextField(blank=True); guidance_text_sw = models.TextField(blank=True)
