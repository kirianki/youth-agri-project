from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
class ConsultationEvent(BaseModel):
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="consultations")
    title = models.CharField(max_length=200); held_on = models.DateField(); venue = models.CharField(max_length=200, blank=True)
    facilitator = models.ForeignKey("people.RegisterParty", null=True, blank=True, on_delete=models.SET_NULL)
    attendance_count = models.PositiveIntegerField(default=0); summary = models.TextField(blank=True)
class TrainingEvent(BaseModel):
    training_type = models.CharField(max_length=20, choices=[("tot","TOT"),("youth","Youth"),("refresher","Refresher"),("other","Other")], db_index=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="training_events")
    site = models.ForeignKey("geography.Site", null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=200); starts_on = models.DateField(); ends_on = models.DateField()
    trainer_staff = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="training_events")
    trainer_party = models.ForeignKey("people.RegisterParty", null=True, blank=True, on_delete=models.SET_NULL)
    cohort_label = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=[("planned","Planned"),("ongoing","Ongoing"),("completed","Completed"),("cancelled","Cancelled")], default="planned", db_index=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(ends_on__gte=models.F("starts_on")), name="ck_training_dates")]
class Attendance(BaseModel):
    event = models.ForeignKey(TrainingEvent, on_delete=models.PROTECT, related_name="attendance")
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    party = models.ForeignKey("people.RegisterParty", null=True, blank=True, on_delete=models.PROTECT)
    present = models.BooleanField(default=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_attendance")
    class Meta:
        constraints = [models.CheckConstraint(condition=(Q(youth__isnull=False, staff__isnull=True, party__isnull=True) | Q(youth__isnull=True, staff__isnull=False, party__isnull=True) | Q(youth__isnull=True, staff__isnull=True, party__isnull=False)), name="ck_attendance_exactly_one_person")]
class Assessment(BaseModel):
    event = models.ForeignKey(TrainingEvent, null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", on_delete=models.PROTECT, related_name="assessments")
    score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    result = models.CharField(max_length=20, choices=[("pass","Pass"),("fail","Fail"),("not_assessed","Not assessed")], default="not_assessed", db_index=True)
    assessor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assessments")
    assessed_on = models.DateField(auto_now_add=True)
