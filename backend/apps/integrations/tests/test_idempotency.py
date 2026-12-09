"""M-Pesa records, idempotency keys, the outbox relay and payment idempotency."""
import pytest
from decimal import Decimal
from django.db import IntegrityError, transaction

from apps.core.models import OutboxEvent
from apps.core.services import publish_outbox
from apps.core.tasks import outbox_relay
from apps.harvest.models import PaymentInstruction
from apps.harvest.services import compute_settlement
from apps.integrations.models import MpesaTransaction
from apps.sync.models import IdempotencyKey
from tests.factories import (
    make_group, make_lot, make_project_region, make_season_crop, make_user, make_youths,
)


@pytest.mark.django_db
def test_mpesa_duplicate_transaction_id_rejected():
    MpesaTransaction.objects.create(
        direction="b2c", transaction_id="TXN-1", amount=Decimal("3300"),
        result_code="0", raw_callback={"id": "TXN-1"},
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MpesaTransaction.objects.create(
                direction="b2c", transaction_id="TXN-1", amount=Decimal("3300"),
                result_code="0", raw_callback={"id": "TXN-1"},
            )
    assert MpesaTransaction.objects.filter(transaction_id="TXN-1").count() == 1


@pytest.mark.django_db
def test_mpesa_transactions_without_an_id_are_not_duplicates():
    # transaction_id is nullable: two callbacks with no transaction id yet
    # are distinct rows, not a uniqueness clash.
    MpesaTransaction.objects.create(direction="c2b", amount=Decimal("100"), raw_callback={})
    MpesaTransaction.objects.create(direction="c2b", amount=Decimal("200"), raw_callback={})
    assert MpesaTransaction.objects.filter(transaction_id__isnull=True).count() == 2


@pytest.mark.django_db
def test_idempotency_key_duplicate_rejected_and_fields_stored():
    IdempotencyKey.objects.create(
        key="webhook-mpesa-1", endpoint="/api/v1/webhooks/mpesa/",
        response_status=200, response_body={"ok": True},
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            IdempotencyKey.objects.create(
                key="webhook-mpesa-1", endpoint="/api/v1/webhooks/mpesa/",
                response_status=200, response_body={"ok": True},
            )
    stored = IdempotencyKey.objects.get(key="webhook-mpesa-1")
    assert stored.response_status == 200
    assert stored.response_body == {"ok": True}


@pytest.mark.django_db
def test_publish_outbox_records_aggregate_and_payload():
    _, region = make_project_region()
    publish_outbox("youth.created", region, {"code": region.code})
    event = OutboxEvent.objects.get(event_type="youth.created")
    assert event.aggregate_type == "Region"
    assert event.aggregate_id == str(region.pk)
    assert event.payload == {"code": "R01"}
    assert event.processed_at is None
    assert event.attempts == 0


@pytest.mark.django_db
def test_outbox_relay_reports_pending_count():
    _, region = make_project_region()
    publish_outbox("youth.created", region, {"code": "R01"})
    publish_outbox("group.created", region, {"code": "R01"})
    assert outbox_relay.run() == {"pending": 2}
    assert OutboxEvent.objects.filter(processed_at__isnull=True).count() == 2


@pytest.mark.django_db
def test_outbox_relay_via_delay_in_eager_mode():
    _, region = make_project_region()
    publish_outbox("youth.created", region, {"code": "R01"})
    result = outbox_relay.delay()
    assert result.get(timeout=10) == {"pending": 1}


def _settlement_with_share():
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    members = make_youths(region, 2)
    lot = make_lot(user, region, season_crop, group=group)
    settlement = compute_settlement(lot=lot, price_per_kg=Decimal("50"), deductions=[],
                                    members=members, computed_by=user)
    line = settlement.lines.filter(line_type="youth_share").first()
    return user, region, members, settlement, line


@pytest.mark.django_db
def test_payment_instruction_idempotency_key_unique():
    _user, region, members, _settlement, _line = _settlement_with_share()
    PaymentInstruction.objects.create(
        code="PAY-1", payee_type="youth", youth=members[0], region=region,
        amount=Decimal("20000"), idempotency_key="pay-1",
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            PaymentInstruction.objects.create(
                code="PAY-2", payee_type="youth", youth=members[1], region=region,
                amount=Decimal("20000"), idempotency_key="pay-1",
            )


@pytest.mark.django_db
def test_payment_instruction_one_active_payment_per_settlement_line():
    _user, region, members, _settlement, line = _settlement_with_share()
    PaymentInstruction.objects.create(
        code="PAY-1", payee_type="youth", youth=members[0], region=region,
        amount=Decimal("20000"), settlement_line=line, idempotency_key="pay-1",
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            PaymentInstruction.objects.create(
                code="PAY-2", payee_type="youth", youth=members[0], region=region,
                amount=Decimal("20000"), settlement_line=line, idempotency_key="pay-2",
            )
