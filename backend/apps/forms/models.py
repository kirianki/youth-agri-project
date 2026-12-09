import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
from .enums import SubmissionStatus, ObligationStatus, Channel
class FormDefinition(BaseModel):
    slug = models.SlugField(unique=True); title_en = models.CharField(max_length=200); title_sw = models.CharField(max_length=200, blank=True)
    purpose = models.CharField(max_length=30, choices=[("crop_report","Crop report"),("field_visit","Field visit"),("attendance","Attendance"),("harvest","Harvest"),("other","Other")], db_index=True)
    owner_role = models.CharField(max_length=100, blank=True); is_active = models.BooleanField(default=True)
class FormVersion(BaseModel):
    definition = models.ForeignKey(FormDefinition, on_delete=models.PROTECT, related_name="versions")
    version_no = models.PositiveIntegerField()
    schema = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("published","Published"),("retired","Retired")], default="draft", db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["definition", "version_no"], name="uq_form_version")]
class FormAssignment(BaseModel):
    form_version = models.ForeignKey(FormVersion, on_delete=models.PROTECT, related_name="assignments")
    scope_type = models.CharField(max_length=20, choices=[("region","Region"),("season_crop","Season/Crop"),("group","Group"),("youth","Youth")])
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    season_crop = models.ForeignKey("seasons.SeasonCrop", null=True, blank=True, on_delete=models.PROTECT)
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    starts_on = models.DateField(); ends_on = models.DateField(null=True, blank=True)
    schedule_rule = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True)
class ReportingObligation(BaseModel):
    assignment = models.ForeignKey(FormAssignment, on_delete=models.PROTECT, related_name="obligations")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    plot_allocation = models.ForeignKey("land.PlotAllocation", null=True, blank=True, on_delete=models.PROTECT)
    season_crop = models.ForeignKey("seasons.SeasonCrop", null=True, blank=True, on_delete=models.PROTECT)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="obligations")
    due_date = models.DateField(db_index=True); grace_until = models.DateField()
    status = models.CharField(max_length=20, choices=ObligationStatus.choices, default=ObligationStatus.UPCOMING, db_index=True)
    submission = models.ForeignKey("Submission", null=True, blank=True, on_delete=models.SET_NULL, related_name="obligations")
    reminder_count = models.PositiveIntegerField(default=0)
    escalated_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    class Meta:
        indexes = [models.Index(fields=["due_date", "status"]), models.Index(fields=["region", "status"])]
class Submission(models.Model):
    """Append-only once received. Client UUID allowed as PK for sync (28.6)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    form_version = models.ForeignKey(FormVersion, on_delete=models.PROTECT, related_name="submissions")
    obligation = models.ForeignKey(ReportingObligation, null=True, blank=True, on_delete=models.SET_NULL, related_name="submissions")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    plot_allocation = models.ForeignKey("land.PlotAllocation", null=True, blank=True, on_delete=models.PROTECT)
    season_crop = models.ForeignKey("seasons.SeasonCrop", null=True, blank=True, on_delete=models.PROTECT)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="submissions")
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.APP)
    status = models.CharField(max_length=30, choices=SubmissionStatus.choices, default=SubmissionStatus.DRAFT, db_index=True)
    observed_on = models.DateField()
    device_created_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    submitted_by_credential = models.ForeignKey("accounts.YouthCredential", null=True, blank=True, on_delete=models.SET_NULL)
    submitted_by_staff = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="submitted_submissions")
    submitted_by_member = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.SET_NULL, related_name="submitted_by_me")
    gps_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_accuracy_m = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_submissions")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    query_message = models.TextField(blank=True)
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    client_payload_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True); updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        indexes = [models.Index(fields=["region", "status"]), models.Index(fields=["season_crop", "status"])]
class SubmissionAnswer(BaseModel):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="answers")
    question_key = models.CharField(max_length=100)
    repeat_index = models.PositiveIntegerField(default=0)
    value_text = models.TextField(blank=True, null=True)
    value_number = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    value_date = models.DateField(null=True, blank=True)
    value_json = models.JSONField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["submission", "question_key", "repeat_index"], name="uq_submission_answer")]
class SubmissionMedia(BaseModel):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="media")
    question_key = models.CharField(max_length=100)
    file = models.CharField(max_length=500, blank=True)  # object-storage key
    content_type = models.CharField(max_length=100, blank=True); size_bytes = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    upload_status = models.CharField(max_length=20, choices=[("pending","Pending"),("uploading","Uploading"),("complete","Complete"),("failed","Failed")], default="pending")
    captured_at = models.DateTimeField(null=True, blank=True); exif_stripped = models.BooleanField(default=False)
