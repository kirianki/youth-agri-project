from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
from .enums import HarvestStatus, SettlementStatus, PaymentStatus
class HarvestLot(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="harvest_lots")
    season_crop = models.ForeignKey("seasons.SeasonCrop", on_delete=models.PROTECT, related_name="harvest_lots")
    plot_allocation = models.ForeignKey("land.PlotAllocation", on_delete=models.PROTECT, related_name="harvest_lots")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    collected_on = models.DateField(); collection_site = models.ForeignKey("geography.Site", null=True, blank=True, on_delete=models.SET_NULL)
    gross_weight_kg = models.DecimalField(max_digits=12, decimal_places=3)
    moisture_pct = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    status = models.CharField(max_length=20, choices=HarvestStatus.choices, default=HarvestStatus.COLLECTED, db_index=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_lots")
class GradingResult(BaseModel):
    lot = models.OneToOneField(HarvestLot, on_delete=models.PROTECT, related_name="grading")
    grade = models.CharField(max_length=50); net_weight_kg = models.DecimalField(max_digits=12, decimal_places=3)
    deduction_weight_kg = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT); graded_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)
class Aggregation(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    season_crop = models.ForeignKey("seasons.SeasonCrop", on_delete=models.PROTECT, related_name="aggregations")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="aggregations")
    total_net_weight_kg = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    status = models.CharField(max_length=20, default="open", db_index=True)
class AggregationLot(BaseModel):
    aggregation = models.ForeignKey(Aggregation, on_delete=models.PROTECT, related_name="lots")
    lot = models.ForeignKey(HarvestLot, on_delete=models.PROTECT, related_name="aggregations")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["lot"], name="uq_lot_one_aggregation")]
class Sale(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    aggregation = models.ForeignKey(Aggregation, null=True, blank=True, on_delete=models.PROTECT)
    lot = models.ForeignKey(HarvestLot, null=True, blank=True, on_delete=models.PROTECT)
    buyer = models.ForeignKey("people.RegisterParty", on_delete=models.PROTECT, related_name="sales")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="sales")
    sold_on = models.DateField(); quantity_kg = models.DecimalField(max_digits=12, decimal_places=3)
    price_per_kg = models.DecimalField(max_digits=14, decimal_places=2)
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("confirmed","Confirmed"),("paid","Paid"),("cancelled","Cancelled")], default="draft", db_index=True)
    invoice_ref = models.CharField(max_length=100, blank=True)
    rule_snapshot = models.ForeignKey("config_rules.RuleSnapshot", null=True, blank=True, on_delete=models.SET_NULL)
class Settlement(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    lot = models.ForeignKey(HarvestLot, on_delete=models.PROTECT, related_name="settlements")
    sale = models.ForeignKey(Sale, null=True, blank=True, on_delete=models.SET_NULL)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="settlements")
    status = models.CharField(max_length=20, choices=SettlementStatus.choices, default=SettlementStatus.DRAFT, db_index=True)
    gross_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    rule_snapshot = models.ForeignKey("config_rules.RuleSnapshot", null=True, blank=True, on_delete=models.SET_NULL)
    computed_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_settlements")
    reversal_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["lot"], condition=Q(status__in=["draft","computed","approved","paid"]), name="uq_one_active_settlement_per_lot")]
class SettlementLine(BaseModel):
    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name="lines")
    line_type = models.CharField(max_length=30, choices=[("gross","Gross"),("input_deduction","Input deduction"),("lease_deduction","Lease deduction"),("transport","Transport"),("other_deduction","Other deduction"),("youth_share","Youth share"),("group_share","Group share"),("project_share","Project share"),("rounding","Rounding")])
    description = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    source_type = models.CharField(max_length=100, blank=True); source_id = models.CharField(max_length=64, blank=True)
class PaymentBatch(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="payment_batches")
    status = models.CharField(max_length=20, default="draft", db_index=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
class PaymentInstruction(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    payee_type = models.CharField(max_length=20, choices=[("youth","Youth"),("group","Group"),("landowner","Landowner"),("supplier","Supplier"),("staff","Staff"),("other","Other")])
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    party = models.ForeignKey("people.RegisterParty", null=True, blank=True, on_delete=models.PROTECT)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="payment_instructions")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=20, choices=[("mpesa_b2c","M-Pesa B2C"),("bank","Bank"),("cash","Cash")], default="mpesa_b2c")
    destination_last4 = models.CharField(max_length=4, blank=True)
    status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.DRAFT, db_index=True)
    settlement_line = models.ForeignKey(SettlementLine, null=True, blank=True, on_delete=models.SET_NULL)
    batch = models.ForeignKey(PaymentBatch, null=True, blank=True, on_delete=models.SET_NULL, related_name="instructions")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_payments")
    sent_at = models.DateTimeField(null=True, blank=True); confirmed_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.TextField(blank=True)
    idempotency_key = models.CharField(max_length=100, unique=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["settlement_line"], condition=Q(status__in=["draft","approved","sent"]), name="uq_one_active_payment_per_line")]
