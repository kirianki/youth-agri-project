from django.conf import settings
from django.db import models
from apps.core.models import BaseModel
class FieldVisit(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="field_visits")
    officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="field_visits")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    plot_allocation = models.ForeignKey("land.PlotAllocation", null=True, blank=True, on_delete=models.PROTECT)
    planned_on = models.DateField(); visited_at = models.DateTimeField(null=True, blank=True)
    visit_type = models.CharField(max_length=20, choices=[("routine","Routine"),("follow_up","Follow-up"),("verification","Verification"),("harvest","Harvest")], default="routine")
    status = models.CharField(max_length=20, choices=[("planned","Planned"),("done","Done"),("missed","Missed"),("cancelled","Cancelled")], default="planned", db_index=True)
    findings = models.TextField(blank=True)
    submission = models.ForeignKey("forms.Submission", null=True, blank=True, on_delete=models.SET_NULL)
class Issue(BaseModel):
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="issues")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    plot_allocation = models.ForeignKey("land.PlotAllocation", null=True, blank=True, on_delete=models.PROTECT)
    category = models.CharField(max_length=20, choices=[("pest","Pest"),("disease","Disease"),("water","Water"),("input","Input"),("land","Land"),("group","Group"),("other","Other")], db_index=True)
    severity = models.CharField(max_length=20, choices=[("low","Low"),("medium","Medium"),("high","High"),("critical","Critical")], default="medium")
    description = models.TextField()
    status = models.CharField(max_length=20, choices=[("open","Open"),("in_progress","In progress"),("resolved","Resolved"),("closed","Closed")], default="open", db_index=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_issues")
    due_date = models.DateField(null=True, blank=True); resolved_at = models.DateTimeField(null=True, blank=True); resolution = models.TextField(blank=True)
class Intervention(BaseModel):
    issue = models.ForeignKey(Issue, null=True, blank=True, on_delete=models.PROTECT, related_name="interventions")
    action_taken = models.TextField(); done_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    done_at = models.DateTimeField(auto_now_add=True); cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    follow_up_on = models.DateField(null=True, blank=True)
