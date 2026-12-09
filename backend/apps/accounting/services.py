"""Posting (39): every entry must balance; closed periods reject posting."""
from decimal import Decimal
from django.db import transaction
from apps.core.services import next_code
from .models import Account, AccountingPeriod, JournalEntry, JournalLine
class UnbalancedJournal(ValueError): pass
class ClosedPeriod(ValueError): pass
def create_journal_entry(*, period, entry_date, description, lines, source_type="", source_id="", posted_by=None):
    """lines: [(account, debit, credit, {dimensions})]."""
    total_debit = sum((Decimal(str(d)) for _, d, _, _ in [(a, d, c, x) for a, d, c, x in lines]), Decimal("0"))
    total_credit = sum((Decimal(str(c)) for _, _, c, _ in lines), Decimal("0"))
    if total_debit != total_credit or total_debit == 0:
        raise UnbalancedJournal(f"Journal must balance: debit {total_debit} != credit {total_credit}")
    if period.status == "closed":
        raise ClosedPeriod("Cannot post to a closed period")
    with transaction.atomic():
        entry = JournalEntry.objects.create(code=next_code("JRN"), period=period, entry_date=entry_date,
            description=description, source_type=source_type, source_id=source_id,
            status="posted", total_debit=total_debit, total_credit=total_credit, posted_by=posted_by)
        for account, debit, credit, dims in lines:
            JournalLine.objects.create(entry=entry, account=account, debit=debit, credit=credit, **dims)
    return entry


# ---------------------------------------------------------------------------
# Event posting (design §39): one balanced entry per business event.
# `source` is a model instance or a dict with: amount, entry_date,
# description/code, region, season, activity, fund, party, youth, group,
# method (mpesa_b2c/bank/cash), recovery_mode (grant/loan/deduction).
# Accounts are resolved by code (created on demand) — never by hardcoded PK.
# ---------------------------------------------------------------------------
from datetime import date as _date

CHART = {
    "1000": ("Bank", "asset"), "1010": ("M-Pesa float", "asset"),
    "1100": ("Receivables - buyers", "asset"), "1150": ("Harvest clearing", "asset"),
    "1200": ("Input stock", "asset"), "1300": ("Advances - youth inputs", "asset"),
    "2000": ("Payables - suppliers", "liability"),
    "2100": ("Payables - landowners", "liability"),
    "2200": ("Payables - youth settlements", "liability"),
    "3000": ("Grant fund balance", "equity"),
    "4000": ("Grant income", "income"), "4100": ("Harvest sale income", "income"),
    "5000": ("Lease expense", "expense"), "5100": ("Input expense", "expense"),
    "5200": ("Training expense", "expense"), "5300": ("Transport", "expense"),
    "5400": ("Project staff costs", "expense"), "5500": ("Admin", "expense"),
}

# event -> (debit_account, credit_account, description). Callable entries
# (inputs_issued, *_paid) resolve the cash account / mode at runtime.
POSTING_MATRIX = {
    "grant_received": ("1000", "4000"),
    "lease_signed": ("5000", "2100"),
    "inputs_purchased": ("1200", "2000"),
    "harvest_sold": ("1100", "4100"),
    "buyer_paid": ("1000", "1100"),
    "settlement_approved": ("1150", "2200"),
}


def get_or_create_account(code):
    name, account_type = CHART[code]
    account, _ = Account.objects.get_or_create(
        code=code, defaults={"name": name, "account_type": account_type})
    return account


def _get(source, key, default=None):
    if source is None:
        return default
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def _dims(source):
    dims = {}
    for key in ("region", "season", "activity", "fund", "party", "youth", "group"):
        value = _get(source, key)
        if value is not None:
            dims[key] = value
    memo = _get(source, "memo") or _get(source, "description") or ""
    if memo:
        dims["memo"] = str(memo)[:500]
    return dims


def _cash_account(source):
    """M-Pesa float for M-Pesa payments, bank otherwise."""
    return "1010" if str(_get(source, "method", "mpesa_b2c")) == "mpesa_b2c" else "1000"


def _open_period_for(entry_date):
    period, _ = AccountingPeriod.objects.get_or_create(
        year=entry_date.year, month=entry_date.month,
        defaults={"status": "open"})
    if period.status == "closed":
        raise ClosedPeriod(f"Accounting period {entry_date.year}-{entry_date.month:02d} is closed")
    return period


def post_event(event_type, source, actor=None):
    """Post one balanced journal entry for a business event (§39).

    Supported events: grant_received, lease_signed, lease_paid,
    inputs_purchased, supplier_paid, inputs_issued, harvest_sold,
    buyer_paid, settlement_approved, youth_paid.
    """
    amount = Decimal(str(_get(source, "amount", "0")))
    if amount <= 0:
        raise ValueError(f"post_event {event_type}: amount must be positive, got {amount}")
    entry_date = _get(source, "entry_date") or _get(source, "date") or _date.today()
    if hasattr(entry_date, "date"):  # datetime -> date
        entry_date = entry_date.date()
    dims = _dims(source)
    code = _get(source, "code") or str(_get(source, "id") or "")
    description = _get(source, "description") or f"{event_type} {code}".strip()
    if event_type in POSTING_MATRIX:
        debit_code, credit_code = POSTING_MATRIX[event_type]
    elif event_type == "lease_paid":
        debit_code, credit_code = "2100", _cash_account(source)
    elif event_type == "supplier_paid":
        debit_code, credit_code = "2000", _cash_account(source)
    elif event_type == "inputs_issued":
        mode = str(_get(source, "recovery_mode", "deduction")).lower()
        if mode == "grant":
            debit_code, credit_code = "5100", "1200"
        else:  # deduction / loan: the youth owes the project for the inputs
            debit_code, credit_code = "1300", "1200"
    elif event_type == "youth_paid":
        debit_code, credit_code = "2200", _cash_account(source)
    else:
        raise ValueError(f"Unknown posting event: {event_type!r}")
    return create_journal_entry(
        period=_open_period_for(entry_date), entry_date=entry_date,
        description=description,
        lines=[(get_or_create_account(debit_code), amount, Decimal("0"), dims),
               (get_or_create_account(credit_code), Decimal("0"), amount, dims)],
        source_type=event_type, source_id=str(code), posted_by=actor)


def reverse_journal_entry(entry, actor, reason):
    """Reverse a posted entry with a mirror entry; the original is kept.

    The reversal swaps debit/credit on every line, keeps the same accounts
    and dimensions, and marks the original ``reversed``.
    """
    if entry.status == "reversed":
        raise ValueError(f"Journal entry {entry.code} is already reversed")
    if entry.status != "posted":
        raise ValueError(f"Only a posted entry can be reversed (got {entry.status!r})")
    lines = []
    for line in entry.lines.select_related("account").all():
        dims = {key: getattr(line, key) for key in
                ("region", "season", "activity", "fund", "party", "youth", "group")
                if getattr(line, key + "_id", None)}
        if line.memo:
            dims["memo"] = line.memo
        lines.append((line.account, line.credit, line.debit, dims))
    with transaction.atomic():
        reversal = create_journal_entry(
            period=_open_period_for(_date.today()), entry_date=_date.today(),
            description=f"Reversal of {entry.code}: {reason}",
            lines=lines, source_type=entry.source_type, source_id=entry.source_id,
            posted_by=actor)
        reversal.reversal_of = entry
        reversal.save(update_fields=["reversal_of"])
        entry.status = "reversed"
        entry.save(update_fields=["status"])
    return reversal

