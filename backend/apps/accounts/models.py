import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
from .enums import ScopeLevel, CredentialStatus, OwnerType

class StaffUser(AbstractUser):
    """Custom user from day one (7.1). email/staff_number login; end-dated."""
    email = models.EmailField(unique=True)
    staff_number = models.CharField(max_length=30, unique=True, null=True, blank=True)
    phone_e164 = models.CharField(max_length=20, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True, default="")
    employment_start_date = models.DateField(null=True, blank=True)
    employment_end_date = models.DateField(null=True, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    default_region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.SET_NULL, related_name="default_staff")
    failed_login_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]
    class Meta:
        app_label = "accounts"
    def __str__(self):
        return self.email

class StaffRegionScope(BaseModel):
    staff = models.ForeignKey(StaffUser, on_delete=models.PROTECT, related_name="region_scopes")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="staff_scopes")
    scope_level = models.CharField(max_length=20, choices=ScopeLevel.choices, default=ScopeLevel.OPERATE)
    class Meta:
        app_label = "accounts"
        constraints = [models.UniqueConstraint(fields=["staff", "region"], name="uq_staff_region_scope")]
    def __str__(self):
        return f"{self.staff} / {self.region} ({self.scope_level})"
# Back-compat alias used by scope helpers: user.assigned_regions
StaffUser.add_to_class("assigned_regions", property(lambda self: StaffRegionScope.objects.filter(staff=self)))

class YouthCredential(BaseModel):
    """Youth reporting credential: group OR individual, exactly one (7.2)."""
    owner_type = models.CharField(max_length=20, choices=OwnerType.choices)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT, related_name="credentials")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT, related_name="credentials")
    username = models.CharField(max_length=100, unique=True)
    pin_hash = models.CharField(max_length=128)
    status = models.CharField(max_length=20, choices=CredentialStatus.choices, default=CredentialStatus.ACTIVE, db_index=True)
    failed_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(StaffUser, null=True, on_delete=models.SET_NULL, related_name="issued_credentials")
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(StaffUser, null=True, blank=True, on_delete=models.SET_NULL, related_name="revoked_credentials")
    class Meta:
        app_label = "accounts"
        constraints = [
            models.CheckConstraint(condition=Q(youth__isnull=False, group__isnull=True) | Q(youth__isnull=True, group__isnull=False), name="ck_credential_exactly_one_owner"),
            models.CheckConstraint(condition=Q(owner_type="individual", youth__isnull=False) | Q(owner_type="group", group__isnull=False), name="ck_credential_owner_type_matches"),
        ]

class Device(BaseModel):
    credential = models.ForeignKey(YouthCredential, null=True, blank=True, on_delete=models.PROTECT, related_name="devices")
    staff = models.ForeignKey(StaffUser, null=True, blank=True, on_delete=models.PROTECT, related_name="devices")
    device_uuid = models.UUIDField(unique=True)
    platform = models.CharField(max_length=50, blank=True)
    app_version = models.CharField(max_length=30, blank=True)
    push_token = models.CharField(max_length=255, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    is_revoked = models.BooleanField(default=False)
    class Meta:
        app_label = "accounts"
        constraints = [models.CheckConstraint(condition=Q(credential__isnull=False, staff__isnull=True) | Q(credential__isnull=True, staff__isnull=False), name="ck_device_exactly_one_owner")]

class RefreshTokenFamily(BaseModel):
    owner_type = models.CharField(max_length=20, choices=[("staff", "Staff"), ("youth", "Youth")])
    owner_id = models.CharField(max_length=64)
    family_id = models.UUIDField(unique=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        app_label = "accounts"

class YouthToken(models.Model):
    """Device-bound youth token. Only the sha256 hash is stored, never the raw token.

    Raw token format: ``<uuid4-hex>.<32-char secret>`` (see services.issue_youth_token).
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    credential = models.ForeignKey(YouthCredential, on_delete=models.PROTECT, related_name="tokens")
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    device_uuid = models.UUIDField(db_index=True)
    device_label = models.CharField(max_length=255, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    is_revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "accounts"

    def __str__(self):
        return f"YouthToken({self.credential.username}, device={self.device_uuid})"

    @classmethod
    def hash_token(cls, raw_token):
        """sha256 hex digest of a raw token. The raw token is never stored."""
        import hashlib
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @property
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() >= self.expires_at
