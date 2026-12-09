from django.conf import settings
from django.db import models
from apps.core.models import BaseModel
class Indicator(BaseModel):
    code = models.CharField(max_length=50, unique=True); name = models.CharField(max_length=200)
    definition = models.TextField(blank=True); unit = models.CharField(max_length=30, blank=True)
    source_query_key = models.CharField(max_length=100)
    target_value = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    disaggregation = models.JSONField(default=dict)
class ReportDraft(BaseModel):
    report_type = models.CharField(max_length=20, choices=[("donor","Donor"),("management","Management"),("region","Region"),("season","Season"),("financial","Financial")], db_index=True)
    period_start = models.DateField(); period_end = models.DateField()
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("in_review","In review"),("signed_off","Signed off"),("sent","Sent")], default="draft", db_index=True)
    figures = models.JSONField(default=dict)
    narrative = models.TextField(blank=True)
    ai_model = models.CharField(max_length=100, blank=True); prompt_log = models.JSONField(null=True, blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="prepared_reports")
    signed_off_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="signed_off_reports")
    signed_off_at = models.DateTimeField(null=True, blank=True); sent_at = models.DateTimeField(null=True, blank=True)
    obligation = models.ForeignKey("forms.ReportingObligation", null=True, blank=True, on_delete=models.SET_NULL)
