"""Cross-cutting tests: payment confirmation -> youth notification, and
the accounting posting matrix (§39) + reversal.

Posting-matrix tests live here (not in apps/accounting/tests) because the
matrix is the integration surface between harvest/payments and the ledger.
"""
import uuid
from datetime import date
from decimal import Decimal

import pytest
from django.db.models import Sum

from apps.accounting.models import Account, JournalEntry, JournalLine
from apps.accounting.services import post_event, reverse_journal_entry
from apps.harvest.models import PaymentInstruction
from apps.integrations.services import DarajaClient
from apps.messaging.models import Notification
from apps.people.models import Consent
from tests.factories import make_project_region, make_user, make_youth


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

def _instruction(region, youth, amount="20000"):
    return PaymentInstruction.objects.create(
        code=f"PAY-{uuid.uuid4().hex[:8].upper()}", payee_type="youth",
        youth=youth, region=region, amount=Decimal(amount), status="approved",
        idempotency_key=f"pay-{uuid.uuid4().hex[:12]}",
    )


@pytest.mark.django_db
def test_payment_confirmation_queues_payment_sent_sms():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    Consent.objects.create(youth=youth, consent_type="messaging", given=True)
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    client.process_b2c_result({"Result": {
        "ResultCode": "0", "ResultDesc": "OK",
        "OriginatorConversationID": instruction.idempotency_key,
        "ConversationID": sent["transaction"].conversation_id,
        "TransactionID": "TXN-9",
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionAmount", "Value": "20000"}]},
    }})
    notification = Notification.objects.get(template__key="payment_sent")
    assert notification.recipient_type == "youth"
    assert notification.recipient_id == str(youth.pk)
    assert notification.status == "queued"
    assert "20000" in notification.body


@pytest.mark.django_db
def test_payment_confirmation_skips_sms_without_consent():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")  # no consent row
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    client.process_b2c_result({"Result": {
        "ResultCode": "0", "ResultDesc": "OK",
        "OriginatorConversationID": instruction.idempotency_key,
        "ConversationID": sent["transaction"].conversation_id,
        "TransactionID": "TXN-9",
        "ResultParameters": {"ResultParameter": []},
    }})
    assert Notification.objects.count() == 0


@pytest.mark.django_db
def test_payment_sent_notification_deduped_across_duplicate_callbacks():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    Consent.objects.create(youth=youth, consent_type="messaging", given=True)
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    payload = {"Result": {
        "ResultCode": "0", "ResultDesc": "OK",
        "OriginatorConversationID": instruction.idempotency_key,
        "ConversationID": sent["transaction"].conversation_id,
        "TransactionID": "TXN-9",
        "ResultParameters": {"ResultParameter": []},
    }}
    client.process_b2c_result(payload)
    client.process_b2c_result(payload)  # duplicate callback
    assert Notification.objects.filter(template__key="payment_sent").count() == 1


# ---------------------------------------------------------------------------
# Posting matrix (§39)
# ---------------------------------------------------------------------------

def _entry_lines(entry):
    return {(line.account.code, str(line.debit), str(line.credit))
            for line in entry.lines.all()}


def _assert_balanced(entry, amount):
    assert entry.total_debit == entry.total_credit == Decimal(amount)
    assert entry.status == "posted"
    assert _entry_lines(entry)


@pytest.mark.django_db
@pytest.mark.parametrize("event,amount,debit,credit", [
    ("grant_received", "500000", "1000", "4000"),
    ("lease_signed", "12000", "5000", "2100"),
    ("lease_paid", "12000", "2100", "1010"),
    ("inputs_purchased", "80000", "1200", "2000"),
    ("supplier_paid", "80000", "2000", "1010"),
    ("harvest_sold", "250000", "1100", "4100"),
    ("buyer_paid", "250000", "1000", "1100"),
    ("settlement_approved", "180000", "1150", "2200"),
    ("youth_paid", "180000", "2200", "1010"),
])
def test_posting_matrix_rows_balance(event, amount, debit, credit):
    _, region = make_project_region()
    user = make_user()
    entry = post_event(event, {"amount": amount, "region": region,
                               "entry_date": date(2027, 3, 1),
                               "description": f"test {event}"}, actor=user)
    _assert_balanced(entry, amount)
    codes = {line.account.code: (line.debit, line.credit)
             for line in entry.lines.all()}
    assert codes[debit][0] == Decimal(amount) and codes[debit][1] == Decimal("0")
    assert codes[credit][1] == Decimal(amount) and codes[credit][0] == Decimal("0")
    assert entry.source_type == event
    assert entry.lines.filter(region=region).count() == 2


@pytest.mark.django_db
def test_inputs_issued_grant_vs_deduction():
    _, region = make_project_region()
    grant = post_event("inputs_issued", {"amount": "15000", "region": region,
                                         "recovery_mode": "grant",
                                         "entry_date": date(2027, 3, 1)})
    _assert_balanced(grant, "15000")
    assert {l.account.code for l in grant.lines.all()} == {"5100", "1200"}
    deduction = post_event("inputs_issued", {"amount": "15000", "region": region,
                                             "recovery_mode": "deduction",
                                             "entry_date": date(2027, 3, 1)})
    assert {l.account.code for l in deduction.lines.all()} == {"1300", "1200"}
    loan = post_event("inputs_issued", {"amount": "15000", "region": region,
                                        "recovery_mode": "loan",
                                        "entry_date": date(2027, 3, 1)})
    assert {l.account.code for l in loan.lines.all()} == {"1300", "1200"}


@pytest.mark.django_db
def test_post_event_creates_missing_accounts_and_rejects_unknown_event():
    _, region = make_project_region()
    assert Account.objects.filter(code="1000").count() == 0
    post_event("grant_received", {"amount": "1000", "region": region,
                                  "entry_date": date(2027, 3, 1)})
    assert Account.objects.filter(code="1000").exists()
    assert Account.objects.filter(code="4000").exists()
    with pytest.raises(ValueError):
        post_event("no_such_event", {"amount": "1000", "region": region})


@pytest.mark.django_db
def test_post_event_rejects_closed_period():
    from apps.accounting.models import AccountingPeriod
    _, region = make_project_region()
    AccountingPeriod.objects.create(year=2027, month=3, status="closed")
    from apps.accounting.services import ClosedPeriod
    with pytest.raises(ClosedPeriod):
        post_event("grant_received", {"amount": "1000", "region": region,
                                      "entry_date": date(2027, 3, 15)})


@pytest.mark.django_db
def test_reverse_journal_entry_restores_balances():
    _, region = make_project_region()
    user = make_user()
    entry = post_event("grant_received", {"amount": "10000", "region": region,
                                          "entry_date": date(2027, 3, 1)},
                       actor=user)
    reversal = reverse_journal_entry(entry, actor=user, reason="wrong fund")
    assert reversal.status == "posted"
    assert reversal.reversal_of_id == entry.pk
    assert reversal.total_debit == reversal.total_credit == Decimal("10000")
    entry.refresh_from_db()
    assert entry.status == "reversed"
    # Net effect across both entries is zero per account.
    for code in ("1000", "4000"):
        totals = JournalLine.objects.filter(account__code=code).aggregate(
            debit=Sum("debit"), credit=Sum("credit"))
        assert totals["debit"] == totals["credit"]
    with pytest.raises(ValueError):
        reverse_journal_entry(entry, actor=user, reason="again")
