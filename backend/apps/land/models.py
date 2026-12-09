from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
from .enums import LeaseStatus, PlotStatus, AllocationStatus
class LandownerProfile(BaseModel):
    party = models.OneToOneField("people.RegisterParty", on_delete=models.PROTECT, related_name="landowner_profile")
    id_document = models.ForeignKey("audit.Document", null=True, blank=True, on_delete=models.SET_NULL)
    next_of_kin = models.CharField(max_length=150, blank=True)
class Parcel(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="parcels")
    landowner = models.ForeignKey("people.RegisterParty", on_delete=models.PROTECT, related_name="parcels")
    name = models.CharField(max_length=150, blank=True)
    area_ha = models.DecimalField(max_digits=10, decimal_places=4)
    gps_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    boundary_geojson = models.JSONField(null=True, blank=True)
    water_access = models.TextField(blank=True); soil_notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=[("identified","Identified"),("available","Available"),("leased","Leased"),("unavailable","Unavailable")], default="identified", db_index=True)
class Lease(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    parcel = models.ForeignKey(Parcel, on_delete=models.PROTECT, related_name="leases")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="leases")
    season = models.ForeignKey("seasons.Season", null=True, blank=True, on_delete=models.PROTECT)
    signer_type = models.CharField(max_length=20, choices=[("project","Project"),("group","Group"),("youth","Youth")], default="project")
    payer_type = models.CharField(max_length=20, choices=[("project","Project"),("group","Group"),("youth","Youth")], default="project")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    rent_basis = models.CharField(max_length=20, choices=[("per_acre","Per acre"),("per_hectare","Per hectare"),("flat","Flat")], default="per_acre")
    rent_rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_rent = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    starts_on = models.DateField(); ends_on = models.DateField()
    status = models.CharField(max_length=20, choices=LeaseStatus.choices, default=LeaseStatus.IDENTIFIED, db_index=True)
    signed_document = models.ForeignKey("audit.Document", null=True, blank=True, on_delete=models.SET_NULL)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_leases")
    rule_snapshot = models.ForeignKey("config_rules.RuleSnapshot", null=True, blank=True, on_delete=models.SET_NULL)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(ends_on__gte=models.F("starts_on")), name="ck_lease_dates")]
class LeasePaymentSchedule(BaseModel):
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="payment_schedule")
    due_date = models.DateField(db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=[("scheduled","Scheduled"),("due","Due"),("paid","Paid"),("overdue","Overdue"),("waived","Waived")], default="scheduled", db_index=True)
    paid_via = models.ForeignKey("harvest.PaymentInstruction", null=True, blank=True, on_delete=models.SET_NULL)
class Plot(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    parcel = models.ForeignKey(Parcel, on_delete=models.PROTECT, related_name="plots")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="plots")
    area_ha = models.DecimalField(max_digits=10, decimal_places=4)
    gps_lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    status = models.CharField(max_length=20, choices=PlotStatus.choices, default=PlotStatus.AVAILABLE, db_index=True)
class PlotAllocation(BaseModel):
    plot = models.ForeignKey(Plot, on_delete=models.PROTECT, related_name="allocations")
    season_crop = models.ForeignKey("seasons.SeasonCrop", on_delete=models.PROTECT, related_name="allocations")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="allocations")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT, related_name="allocations")
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT, related_name="allocations")
    allocated_area_ha = models.DecimalField(max_digits=10, decimal_places=4)
    allocated_on = models.DateField(auto_now_add=True); released_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=AllocationStatus.choices, default=AllocationStatus.ACTIVE, db_index=True)
    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(group__isnull=False, youth__isnull=True) | Q(group__isnull=True, youth__isnull=False), name="ck_allocation_exactly_one_owner"),
            models.UniqueConstraint(fields=["plot", "season_crop"], condition=Q(status="active"), name="uq_one_active_allocation_per_plot_season"),
        ]
