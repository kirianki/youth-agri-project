import hashlib, hmac
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.fields import EncryptedCharField
from apps.core.models import BaseModel
from .enums import YouthStatus, GroupStatus, MembershipRole, PartyType, PaymentMethod

def _hash(value):
    key = (getattr(settings, "FIELD_ENCRYPTION_KEY", "") or "dev-key").encode()
    return hmac.new(key, str(value).encode(), hashlib.sha256).hexdigest() if value else None

class Youth(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="youths", db_index=True)
    first_name = models.CharField(max_length=100); last_name = models.CharField(max_length=100)
    phone_e164 = models.CharField(max_length=20, db_index=True)
    alt_phone = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=30, blank=True)
    national_id = EncryptedCharField(blank=True, null=True)
    national_id_hash = models.CharField(max_length=64, null=True, blank=True, unique=True)
    national_id_last4 = models.CharField(max_length=4, blank=True)
    village = models.CharField(max_length=100, blank=True); ward = models.CharField(max_length=100, blank=True)
    gps_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    preferred_language = models.CharField(max_length=5, choices=[("en","English"),("sw","Kiswahili")], default="en")
    has_smartphone = models.BooleanField(default=False)
    mpesa_phone_e164 = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=20, choices=YouthStatus.choices, default=YouthStatus.REGISTERED, db_index=True)
    registered_on = models.DateField(auto_now_add=True)
    exit_reason = models.TextField(blank=True); exited_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    def save(self, *args, **kwargs):
        if self.national_id:
            self.national_id_hash = _hash(self.national_id)
            self.national_id_last4 = str(self.national_id)[-4:]
        super().save(*args, **kwargs)
    def __str__(self): return f"{self.code} {self.first_name} {self.last_name}"
    class Meta:
        indexes = [models.Index(fields=["region", "status"]), models.Index(fields=["phone_e164"])]

class EligibilityCheck(BaseModel):
    youth = models.ForeignKey(Youth, on_delete=models.PROTECT, related_name="eligibility_checks")
    criterion_key = models.CharField(max_length=100)
    result = models.CharField(max_length=20, choices=[("pass","Pass"),("fail","Fail"),("waived","Waived")], db_index=True)
    evidence_note = models.TextField(blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="eligibility_checks")
    checked_at = models.DateTimeField(auto_now_add=True)
    waiver_approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="eligibility_waivers")
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(result__in=["pass","fail"]) | Q(result="waived", waiver_approved_by__isnull=False), name="ck_waiver_needs_approver")]

class Consent(BaseModel):
    youth = models.ForeignKey(Youth, on_delete=models.PROTECT, related_name="consents")
    consent_type = models.CharField(max_length=30, choices=[("participation","Participation"),("data_processing","Data processing"),("photo","Photo"),("messaging","Messaging")])
    given = models.BooleanField(default=False); given_at = models.DateTimeField(null=True, blank=True)
    method = models.CharField(max_length=30, choices=[("signed_form","Signed form"),("in_app","In app"),("witnessed","Witnessed")], blank=True)
    document = models.ForeignKey("audit.Document", null=True, blank=True, on_delete=models.SET_NULL)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

class Group(BaseModel):
    code = models.CharField(max_length=30, unique=True, db_index=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="groups", db_index=True)
    name = models.CharField(max_length=150)
    status = models.CharField(max_length=20, choices=GroupStatus.choices, default=GroupStatus.FORMING, db_index=True)
    formed_on = models.DateField(auto_now_add=True); closed_on = models.DateField(null=True, blank=True)
    target_size = models.PositiveIntegerField(default=10)
    meeting_point = models.CharField(max_length=200, blank=True); notes = models.TextField(blank=True)
    def __str__(self): return f"{self.code} {self.name}"

class GroupMembership(BaseModel):
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="memberships")
    youth = models.ForeignKey(Youth, on_delete=models.PROTECT, related_name="memberships")
    role = models.CharField(max_length=20, choices=MembershipRole.choices, default=MembershipRole.MEMBER)
    joined_on = models.DateField(auto_now_add=True); left_on = models.DateField(null=True, blank=True)
    @property
    def is_active(self): return self.left_on is None
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "youth"], condition=Q(left_on__isnull=True), name="uq_active_membership_per_youth_group"),
            models.UniqueConstraint(fields=["group", "role"], condition=Q(left_on__isnull=True, role__in=["chair","secretary","treasurer"]), name="uq_one_active_officer_per_role"),
        ]

class RegisterParty(BaseModel):
    """Donors/landowners/suppliers/buyers: NO login path, by design (7.3)."""
    party_type = models.CharField(max_length=20, choices=PartyType.choices, db_index=True)
    name = models.CharField(max_length=200); code = models.CharField(max_length=30, unique=True)
    contact_person = models.CharField(max_length=150, blank=True)
    phone_e164 = models.CharField(max_length=20, blank=True, db_index=True)
    email = models.EmailField(blank=True); address = models.TextField(blank=True)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    tax_pin = EncryptedCharField(blank=True, null=True)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.NONE)
    payment_phone = EncryptedCharField(blank=True, null=True)
    bank_name = models.CharField(max_length=100, blank=True)
    bank_account = EncryptedCharField(blank=True, null=True)
    payment_last4 = models.CharField(max_length=4, blank=True)
    is_active = models.BooleanField(default=True); notes = models.TextField(blank=True)
    def __str__(self): return f"{self.name} ({self.party_type})"
