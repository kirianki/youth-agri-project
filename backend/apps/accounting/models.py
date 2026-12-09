import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.models import BaseModel
class Account(BaseModel):
    code = models.CharField(max_length=20, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    account_type = models.CharField(max_length=20, choices=[("asset","Asset"),("liability","Liability"),("equity","Equity"),("income","Income"),("expense","Expense")])
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    is_postable = models.BooleanField(default=True); is_active = models.BooleanField(default=True)
class Fund(BaseModel):
    name = models.CharField(max_length=150); code = models.CharField(max_length=30, unique=True)
    donor = models.ForeignKey("people.RegisterParty", null=True, blank=True, on_delete=models.SET_NULL)
    starts_on = models.DateField(null=True, blank=True); ends_on = models.DateField(null=True, blank=True)
class AccountingPeriod(BaseModel):
    year = models.PositiveIntegerField(); month = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=[("open","Open"),("closing","Closing"),("closed","Closed")], default="open", db_index=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    closed_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["year", "month"], name="uq_accounting_period")]
class JournalEntry(models.Model):
    """Append-only once posted; corrections are reversals (16)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=20, unique=True, db_index=True)
    period = models.ForeignKey(AccountingPeriod, on_delete=models.PROTECT)
    entry_date = models.DateField(db_index=True); description = models.TextField()
    source_type = models.CharField(max_length=100, blank=True); source_id = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("posted","Posted"),("reversed","Reversed")], default="draft", db_index=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    posted_at = models.DateTimeField(null=True, blank=True)
    reversal_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    total_debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.SET_NULL)
    season = models.ForeignKey("seasons.Season", null=True, blank=True, on_delete=models.SET_NULL)
    activity = models.ForeignKey("projects.WorkplanItem", null=True, blank=True, on_delete=models.SET_NULL)
    fund = models.ForeignKey(Fund, null=True, blank=True, on_delete=models.SET_NULL)
    party = models.ForeignKey("people.RegisterParty", null=True, blank=True, on_delete=models.SET_NULL)
    youth = models.ForeignKey("people.Youth", null=True, blank=True, on_delete=models.SET_NULL)
    group = models.ForeignKey("people.Group", null=True, blank=True, on_delete=models.SET_NULL)
    memo = models.TextField(blank=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(debit__gt=0, credit=0) | Q(credit__gt=0, debit=0), name="ck_journal_line_debit_xor_credit")]
class Budget(BaseModel):
    name = models.CharField(max_length=150); fund = models.ForeignKey(Fund, null=True, blank=True, on_delete=models.SET_NULL)
    season = models.ForeignKey("seasons.Season", null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=[("draft","Draft"),("approved","Approved"),("revised","Revised"),("closed","Closed")], default="draft")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
class BudgetLine(BaseModel):
    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.PROTECT)
    activity = models.ForeignKey("projects.WorkplanItem", null=True, blank=True, on_delete=models.PROTECT)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    period_start = models.DateField(); period_end = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
class BankAccount(BaseModel):
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=20, choices=[("bank","Bank"),("mpesa_till","M-Pesa till"),("mpesa_paybill","M-Pesa paybill"),("cash","Cash")])
    account_last4 = models.CharField(max_length=4, blank=True)
    gl_account = models.ForeignKey(Account, on_delete=models.PROTECT)
class StatementLine(BaseModel):
    bank_account = models.ForeignKey(BankAccount, on_delete=models.PROTECT, related_name="statement_lines")
    txn_date = models.DateField(); amount = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=200); narrative = models.TextField(blank=True)
    matched_journal_line = models.ForeignKey(JournalLine, null=True, blank=True, on_delete=models.SET_NULL)
    match_status = models.CharField(max_length=20, choices=[("unmatched","Unmatched"),("auto_matched","Auto matched"),("manual_matched","Manual matched"),("ignored","Ignored")], default="unmatched")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["bank_account", "reference", "amount", "txn_date"], name="uq_statement_line_import")]
