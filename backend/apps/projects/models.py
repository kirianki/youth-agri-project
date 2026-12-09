from django.conf import settings
from django.db import models
from apps.core.models import BaseModel
class WorkplanItem(BaseModel):
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    title = models.CharField(max_length=200)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="workplan_items")
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    planned_start = models.DateField(); planned_end = models.DateField()
    actual_start = models.DateField(null=True, blank=True); actual_end = models.DateField(null=True, blank=True)
    percent_complete = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=[("not_started","Not started"),("in_progress","In progress"),("blocked","Blocked"),("done","Done"),("cancelled","Cancelled")], default="not_started", db_index=True)
    budget_line = models.ForeignKey("accounting.BudgetLine", null=True, blank=True, on_delete=models.SET_NULL)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(percent_complete__gte=0, percent_complete__lte=100), name="ck_percent_complete_range")]
class Milestone(BaseModel):
    title = models.CharField(max_length=200); due_date = models.DateField(db_index=True)
    workplan_item = models.ForeignKey(WorkplanItem, null=True, blank=True, on_delete=models.PROTECT)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    evidence_required = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=[("upcoming","Upcoming"),("achieved","Achieved"),("missed","Missed")], default="upcoming", db_index=True)
    achieved_at = models.DateTimeField(null=True, blank=True)
    evidence_document = models.ForeignKey("audit.Document", null=True, blank=True, on_delete=models.SET_NULL)
class Task(BaseModel):
    title = models.CharField(max_length=200); description = models.TextField(blank=True)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_tasks")
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    workplan_item = models.ForeignKey(WorkplanItem, null=True, blank=True, on_delete=models.PROTECT)
    related_type = models.CharField(max_length=100, blank=True); related_id = models.CharField(max_length=64, blank=True)
    priority = models.CharField(max_length=20, choices=[("low","Low"),("normal","Normal"),("high","High"),("urgent","Urgent")], default="normal")
    due_date = models.DateField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=[("todo","To do"),("in_progress","In progress"),("blocked","Blocked"),("done","Done"),("cancelled","Cancelled")], default="todo", db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True); checklist = models.JSONField(default=list)
class CalendarEvent(BaseModel):
    title = models.CharField(max_length=200)
    event_type = models.CharField(max_length=30, choices=[("training","Training"),("planting","Planting"),("distribution","Distribution"),("visit","Visit"),("lease","Lease"),("harvest","Harvest"),("payment","Payment"),("meeting","Meeting"),("report_due","Report due"),("deadline","Deadline"),("other","Other")], db_index=True)
    starts_at = models.DateTimeField(); ends_at = models.DateTimeField(); all_day = models.BooleanField(default=False)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    source_type = models.CharField(max_length=100, blank=True); source_id = models.CharField(max_length=64, blank=True)
    visibility = models.CharField(max_length=20, choices=[("project","Project"),("region","Region"),("owner","Owner")], default="project")
    is_overridden = models.BooleanField(default=False)
class Risk(BaseModel):
    title = models.CharField(max_length=200); category = models.CharField(max_length=100, blank=True)
    likelihood = models.PositiveIntegerField(default=3); impact = models.PositiveIntegerField(default=3)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    mitigation = models.TextField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_risks")
    review_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=[("open","Open"),("monitoring","Monitoring"),("closed","Closed"),("occurred","Occurred")], default="open", db_index=True)
    @property
    def score(self): return self.likelihood * self.impact
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(likelihood__gte=1, likelihood__lte=5, impact__gte=1, impact__lte=5), name="ck_risk_1_to_5")]
class Meeting(BaseModel):
    title = models.CharField(max_length=200); held_at = models.DateTimeField()
    chair = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="chaired_meetings")
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    attendees = models.JSONField(default=list); agenda = models.TextField(blank=True); minutes = models.TextField(blank=True)
    document = models.ForeignKey("audit.Document", null=True, blank=True, on_delete=models.SET_NULL)
