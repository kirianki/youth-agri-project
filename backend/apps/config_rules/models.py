import uuid
from django.conf import settings
from django.db import models
from apps.core.models import BaseModel
from .enums import ValueType, ScopeType, ConfigStatus, ApprovalStatus
class ConfigSetting(BaseModel):
    key = models.CharField(max_length=200, unique=True)  # e.g. inputs.recovery_mode
    value_type = models.CharField(max_length=20, choices=ValueType.choices)
    description = models.TextField(blank=True)
    is_material = models.BooleanField(default=False)
    allowed_scopes = models.JSONField(default=list)
    def __str__(self): return self.key
class ConfigVersion(BaseModel):
    setting = models.ForeignKey(ConfigSetting, on_delete=models.PROTECT, related_name="versions")
    scope_type = models.CharField(max_length=20, choices=ScopeType.choices, default=ScopeType.PROJECT)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    season_crop = models.ForeignKey("seasons.SeasonCrop", null=True, blank=True, on_delete=models.PROTECT)
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    value = models.JSONField()
    effective_from = models.DateField(db_index=True); effective_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=ConfigStatus.choices, default=ConfigStatus.DRAFT, db_index=True)
    reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_config_versions")
    approved_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        indexes = [models.Index(fields=["setting", "scope_type", "status", "effective_from"])]
    def __str__(self): return f"{self.setting.key}@{self.scope_type} {self.effective_from}"
class RuleSnapshot(models.Model):
    """Immutable frozen config for a transaction (10). No BaseModel soft-delete."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    context_type = models.CharField(max_length=100); context_id = models.CharField(max_length=64)
    resolved = models.JSONField(default=dict)
    formula_versions = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: app_label = "config_rules"
class ApprovalRequest(BaseModel):
    subject_type = models.CharField(max_length=100); subject_id = models.CharField(max_length=64)
    action = models.CharField(max_length=100); payload = models.JSONField(default=dict)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approval_requests")
    requested_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING, db_index=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_decisions")
    decided_at = models.DateTimeField(null=True, blank=True); decision_reason = models.TextField(blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=~models.Q(decided_by=models.F("requested_by")), name="ck_approval_maker_checker")]
