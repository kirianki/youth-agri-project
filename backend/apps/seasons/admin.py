from django.contrib import admin
from .models import Crop, Season, SeasonCrop, GrowthStage, CropCalendarEntry
for m in (Crop, Season, SeasonCrop, GrowthStage, CropCalendarEntry): admin.site.register(m)
