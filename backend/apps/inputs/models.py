import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
from .enums import DistributionStatus, MovementType, RecoveryMode
class InputItem(BaseModel):
    code = models.CharField(max_length=30, unique=True); name = models.CharField(max_length=150)
    category = models.CharField(max_length=20, choices=[("seed","Seed"),("fertiliser","Fertiliser"),("pesticide","Pesticide"),("tool","Tool"),("other","Other")], db_index=True)
    unit = models.CharField(max_length=20, default="kg"); pack_size = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    crop = models.ForeignKey("seasons.Crop", null=True, blank=True, on_delete=models.SET_NULL); is_active = models.BooleanField(default=True)
class Store(BaseModel):
    site = models.ForeignKey("geography.Site", on_delete=models.PROTECT, related_name="stores")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="stores")
    name = models.CharField(max_length=150); storekeeper = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
class PurchaseRequest(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="purchase_requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_requests")
    needed_by = models.DateField(); justification = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("pending_approval","Pending approval"),("approved","Approved"),("rejected","Rejected"),("ordered","Ordered"),("cancelled","Cancelled")], default="draft", db_index=True)
    estimated_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
class PurchaseRequestLine(BaseModel):
    request = models.ForeignKey(PurchaseRequest, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(InputItem, on_delete=models.PROTECT); quantity = models.DecimalField(max_digits=12, decimal_places=3)
    estimated_unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
class Quotation(BaseModel):
    request = models.ForeignKey(PurchaseRequest, on_delete=models.PROTECT, related_name="quotations")
    supplier = models.ForeignKey("people.RegisterParty", on_delete=models.PROTECT)
    quoted_total = models.DecimalField(max_digits=14, decimal_places=2); valid_until = models.DateField(null=True, blank=True)
    is_selected = models.BooleanField(default=False)
class PurchaseOrder(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    request = models.ForeignKey(PurchaseRequest, null=True, blank=True, on_delete=models.SET_NULL)
    supplier = models.ForeignKey("people.RegisterParty", on_delete=models.PROTECT, related_name="purchase_orders")
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="purchase_orders")
    ordered_on = models.DateField(auto_now_add=True); expected_on = models.DateField(null=True, blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("approved","Approved"),("sent","Sent"),("partially_received","Partially received"),("received","Received"),("cancelled","Cancelled")], default="draft", db_index=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_purchase_orders")
class PurchaseOrderLine(BaseModel):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(InputItem, on_delete=models.PROTECT); quantity = models.DecimalField(max_digits=12, decimal_places=3)
    agreed_unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
class GoodsReceipt(BaseModel):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    store = models.ForeignKey(Store, on_delete=models.PROTECT)
    received_on = models.DateField(auto_now_add=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    delivery_note_ref = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, default="received", db_index=True)
class GoodsReceiptLine(BaseModel):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(InputItem, on_delete=models.PROTECT); quantity_received = models.DecimalField(max_digits=12, decimal_places=3)
    batch_no = models.CharField(max_length=50, blank=True); expiry_date = models.DateField(null=True, blank=True)
class StockBalance(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(Store, on_delete=models.PROTECT); item = models.ForeignKey(InputItem, on_delete=models.PROTECT)
    batch_no = models.CharField(max_length=50, default="", blank=True)
    quantity_on_hand = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["store", "item", "batch_no"], name="uq_stock_balance")]
class StockMovement(models.Model):
    """Append-only (28.1)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(Store, on_delete=models.PROTECT); item = models.ForeignKey(InputItem, on_delete=models.PROTECT)
    batch_no = models.CharField(max_length=50, default="", blank=True)
    movement_type = models.CharField(max_length=20, choices=MovementType.choices, db_index=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    source_type = models.CharField(max_length=100, blank=True); source_id = models.CharField(max_length=64, blank=True)
    moved_at = models.DateTimeField(auto_now_add=True); moved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.TextField(blank=True); override_approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_overrides")
class InputDistribution(BaseModel):
    code = models.CharField(max_length=20, unique=True)
    region = models.ForeignKey("geography.Region", on_delete=models.PROTECT, related_name="distributions")
    season_crop = models.ForeignKey("seasons.SeasonCrop", on_delete=models.PROTECT, related_name="distributions")
    plot_allocation = models.ForeignKey("land.PlotAllocation", on_delete=models.PROTECT, related_name="distributions")
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.PROTECT)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.PROTECT)
    store = models.ForeignKey(Store, on_delete=models.PROTECT)
    planned_on = models.DateField(null=True, blank=True); issued_on = models.DateField(null=True, blank=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="issued_distributions")
    status = models.CharField(max_length=20, choices=DistributionStatus.choices, default=DistributionStatus.PLANNED, db_index=True)
    recovery_mode = models.CharField(max_length=20, choices=RecoveryMode.choices, default=RecoveryMode.DEDUCTION)
    rule_snapshot = models.ForeignKey("config_rules.RuleSnapshot", null=True, blank=True, on_delete=models.SET_NULL)
    acknowledged_by_name = models.CharField(max_length=150, blank=True)
    acknowledgement_method = models.CharField(max_length=20, choices=[("signature","Signature"),("pin","PIN"),("photo","Photo")], blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(group__isnull=False, youth__isnull=True) | Q(group__isnull=True, youth__isnull=False), name="ck_distribution_exactly_one_target")]
class InputDistributionLine(BaseModel):
    distribution = models.ForeignKey(InputDistribution, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(InputItem, on_delete=models.PROTECT); quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
