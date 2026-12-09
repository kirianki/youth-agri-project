from django.contrib import admin
from .models import ConsultationEvent, TrainingEvent, Attendance, Assessment
for m in (ConsultationEvent, TrainingEvent, Attendance, Assessment): admin.site.register(m)
