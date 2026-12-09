from django.contrib import admin
from .models import Indicator, ReportDraft
for m in (Indicator, ReportDraft): admin.site.register(m)
