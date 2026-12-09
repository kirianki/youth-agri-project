import pytest
from decimal import Decimal
from django.db import IntegrityError, transaction
from apps.accounting.models import Account, AccountingPeriod, JournalEntry, JournalLine
from apps.accounting.services import ClosedPeriod, create_journal_entry, UnbalancedJournal
from tests.factories import make_project_region


@pytest.mark.django_db
def test_journal_must_balance():
    period = AccountingPeriod.objects.create(year=2027, month=3)
    bank = Account.objects.create(code="1000", name="Bank", account_type="asset")
    income = Account.objects.create(code="4000", name="Grant income", account_type="income")
    with pytest.raises(UnbalancedJournal):
        create_journal_entry(period=period, entry_date="2027-03-01", description="bad",
            lines=[(bank, Decimal("100"), Decimal("0"), {}), (income, Decimal("0"), Decimal("50"), {})])
    e = create_journal_entry(period=period, entry_date="2027-03-01", description="grant",
        lines=[(bank, Decimal("100"), Decimal("0"), {}), (income, Decimal("0"), Decimal("100"), {})])
    assert e.total_debit == e.total_credit == Decimal("100")


def _accounts():
    bank = Account.objects.create(code="1000", name="Bank", account_type="asset")
    income = Account.objects.create(code="4000", name="Grant income", account_type="income")
    expense = Account.objects.create(code="5000", name="Inputs", account_type="expense")
    return bank, income, expense


@pytest.mark.django_db
def test_journal_zero_total_rejected():
    period = AccountingPeriod.objects.create(year=2027, month=3)
    bank, income, _ = _accounts()
    with pytest.raises(UnbalancedJournal):
        create_journal_entry(period=period, entry_date="2027-03-01", description="zero",
            lines=[(bank, Decimal("0"), Decimal("0"), {}), (income, Decimal("0"), Decimal("0"), {})])
    assert JournalEntry.objects.count() == 0


@pytest.mark.django_db
def test_journal_closed_period_rejected():
    period = AccountingPeriod.objects.create(year=2027, month=3, status="closed")
    bank, income, _ = _accounts()
    with pytest.raises(ClosedPeriod):
        create_journal_entry(period=period, entry_date="2027-03-01", description="late",
            lines=[(bank, Decimal("100"), Decimal("0"), {}), (income, Decimal("0"), Decimal("100"), {})])
    assert JournalEntry.objects.count() == 0


@pytest.mark.django_db
def test_journal_three_line_balanced_entry_and_totals_stored():
    _, region = make_project_region()
    period = AccountingPeriod.objects.create(year=2027, month=3)
    bank, income, expense = _accounts()
    entry = create_journal_entry(
        period=period, entry_date="2027-03-01", description="grant spent",
        lines=[
            (expense, Decimal("60"), Decimal("0"), {"region": region, "memo": "seed"}),
            (expense, Decimal("40"), Decimal("0"), {}),
            (bank, Decimal("0"), Decimal("100"), {}),
        ],
    )
    assert entry.status == "posted"
    assert entry.total_debit == Decimal("100")
    assert entry.total_credit == Decimal("100")
    assert entry.lines.count() == 3
    first = entry.lines.get(memo="seed")
    assert first.debit == Decimal("60")
    assert first.credit == Decimal("0")
    assert first.region == region
    assert sum((line.debit for line in entry.lines.all()), Decimal("0")) == Decimal("100")
    assert sum((line.credit for line in entry.lines.all()), Decimal("0")) == Decimal("100")


@pytest.mark.django_db
def test_journal_line_debit_xor_credit_enforced():
    period = AccountingPeriod.objects.create(year=2027, month=3)
    bank, income, _ = _accounts()
    entry = create_journal_entry(period=period, entry_date="2027-03-01", description="grant",
        lines=[(bank, Decimal("100"), Decimal("0"), {}), (income, Decimal("0"), Decimal("100"), {})])
    # Both debit and credit on one line.
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            JournalLine.objects.create(entry=entry, account=bank, debit=Decimal("50"), credit=Decimal("50"))
    # Neither debit nor credit on one line.
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            JournalLine.objects.create(entry=entry, account=bank, debit=Decimal("0"), credit=Decimal("0"))
    assert entry.lines.count() == 2
