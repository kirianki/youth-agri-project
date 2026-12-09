"""M-Pesa Daraja tests (mock mode): B2C send, callbacks, idempotency,
timeout safety, status-query-before-retry, reversal, webhooks."""
import uuid
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.harvest.models import PaymentInstruction
from apps.integrations.models import MpesaTransaction
from apps.integrations.services import DarajaClient, ProviderError
from apps.integrations.tasks import mpesa_reconcile, payment_retry
from tests.factories import make_project_region, make_user, make_youth


def _instruction(region, youth, amount="20000", status="approved", code=None):
    code = code or f"PAY-{uuid.uuid4().hex[:8].upper()}"
    return PaymentInstruction.objects.create(
        code=code, payee_type="youth", youth=youth, region=region,
        amount=Decimal(amount), status=status,
        idempotency_key=f"pay-{uuid.uuid4().hex[:12]}",
    )


def _result_payload(instruction, conversation_id, result_code="0", txn_id="TXN-1",
                    amount="20000"):
    return {"Result": {
        "ResultCode": result_code,
        "ResultDesc": "OK" if result_code == "0" else "Failed",
        "OriginatorConversationID": instruction.idempotency_key,
        "ConversationID": conversation_id,
        "TransactionID": txn_id,
        "ResultParameters": {"ResultParameter": [
            {"Key": "TransactionAmount", "Value": amount},
            {"Key": "TransactionReceipt", "Value": txn_id},
        ]},
    }}


@pytest.mark.django_db
def test_mock_b2c_success_marks_sent_and_records_transaction():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    result = DarajaClient().b2c_payment(instruction)
    instruction.refresh_from_db()
    assert instruction.status == "sent"
    assert instruction.sent_at is not None
    assert instruction.destination_last4 == "0001"
    txn = MpesaTransaction.objects.get(payment_instruction=instruction)
    assert txn.conversation_id == f"mock-{instruction.code}"
    assert txn.result_code == "0"
    assert result["response"]["ResponseCode"] == "0"


@pytest.mark.django_db
def test_b2c_payment_rejects_wrong_status_and_missing_phone():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    draft = _instruction(region, youth, status="draft")
    with pytest.raises(ProviderError):
        DarajaClient().b2c_payment(draft)
    youth.mpesa_phone_e164 = ""
    youth.phone_e164 = ""
    youth.save(update_fields=["mpesa_phone_e164", "phone_e164"])
    approved = _instruction(region, youth)
    with pytest.raises(ProviderError):
        DarajaClient().b2c_payment(approved)


@pytest.mark.django_db
def test_success_callback_confirms_and_duplicate_is_idempotent():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    payload = _result_payload(instruction, sent["transaction"].conversation_id)
    first = client.process_b2c_result(payload)
    assert first["duplicate"] is False
    assert first["instruction_status"] == "confirmed"
    second = client.process_b2c_result(payload)
    assert second["duplicate"] is True
    assert second["instruction_status"] == "confirmed"
    instruction.refresh_from_db()
    assert instruction.status == "confirmed"
    assert instruction.confirmed_at is not None
    assert MpesaTransaction.objects.filter(payment_instruction=instruction).count() == 1


@pytest.mark.django_db
def test_failure_callback_marks_failed_with_reason():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    payload = _result_payload(instruction, sent["transaction"].conversation_id,
                              result_code="2001", txn_id="TXN-FAIL")
    payload["Result"]["ResultDesc"] = "Insufficient funds"
    outcome = client.process_b2c_result(payload)
    assert outcome["instruction_status"] == "failed"
    instruction.refresh_from_db()
    assert instruction.status == "failed"
    assert "Insufficient funds" in instruction.failure_reason


@pytest.mark.django_db
def test_out_of_order_callback_confirms_without_send_row():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    payload = _result_payload(instruction, "mock-unknown-conv")
    outcome = DarajaClient().process_b2c_result(payload)
    assert outcome["instruction_status"] == "confirmed"
    assert outcome["duplicate"] is False
    instruction.refresh_from_db()
    assert instruction.status == "confirmed"
    assert MpesaTransaction.objects.filter(payment_instruction=instruction).count() == 1


@pytest.mark.django_db
def test_timeout_never_resends_and_queues_review():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    payload = {"ConversationID": sent["transaction"].conversation_id,
               "OriginatorConversationID": instruction.idempotency_key}
    outcome = client.process_b2c_timeout(payload)
    assert outcome["instruction_status"] == "failed"
    instruction.refresh_from_db()
    assert instruction.status == "failed"
    assert "timeout" in instruction.failure_reason.lower()
    assert "do NOT re-send" in instruction.failure_reason
    # No second transaction was created: nothing was re-sent.
    assert MpesaTransaction.objects.filter(payment_instruction=instruction).count() == 1
    # A manual-review notification was queued for finance.
    from apps.messaging.models import Notification
    assert Notification.objects.filter(
        related_type="PaymentInstruction",
        related_id=str(instruction.pk)).exists()


@pytest.mark.django_db
def test_payment_retry_confirms_via_status_query_without_resending(monkeypatch):
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth, status="failed")
    MpesaTransaction.objects.create(
        direction="b2c", conversation_id="mock-abc", amount=Decimal("20000"),
        result_code="0", raw_callback={}, payment_instruction=instruction)
    result = payment_retry.run()
    assert result["confirmed_via_query"] == 1
    assert result["retried"] == 0
    instruction.refresh_from_db()
    assert instruction.status == "confirmed"
    assert MpesaTransaction.objects.filter(payment_instruction=instruction).count() == 1


@pytest.mark.django_db
def test_payment_retry_resends_only_after_unknown_status(monkeypatch):
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth, status="failed")
    MpesaTransaction.objects.create(
        direction="b2c", conversation_id="mock-abc", amount=Decimal("20000"),
        result_code="0", raw_callback={}, payment_instruction=instruction)
    monkeypatch.setattr(DarajaClient, "query_transaction_status",
                        lambda self, cid: {"status": "unknown", "result_code": None,
                                           "raw": {}})
    result = payment_retry.run()
    assert result["retried"] == 1
    instruction.refresh_from_db()
    assert instruction.status == "sent"
    assert MpesaTransaction.objects.filter(payment_instruction=instruction).count() == 2


@pytest.mark.django_db
def test_payment_retry_leaves_max_attempts_for_manual_review():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth, status="failed")
    for i in range(3):
        MpesaTransaction.objects.create(
            direction="b2c", conversation_id=f"mock-{i}", amount=Decimal("20000"),
            result_code="0", raw_callback={}, payment_instruction=instruction)
    result = payment_retry.run()
    assert result["left_for_manual"] == 1
    assert result["retried"] == 0
    instruction.refresh_from_db()
    assert instruction.status == "failed"


@pytest.mark.django_db
def test_reversal_workflow_marks_original_only_after_callback():
    _, region = make_project_region()
    user = make_user()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    client = DarajaClient()
    sent = client.b2c_payment(instruction)
    client.process_b2c_result(
        _result_payload(instruction, sent["transaction"].conversation_id))
    instruction.refresh_from_db()
    assert instruction.status == "confirmed"
    out = client.reverse_payment(instruction, reason="wrong amount", actor=user)
    reversal = out["reversal_instruction"]
    assert reversal.status == "sent"
    assert reversal.amount == instruction.amount
    instruction.refresh_from_db()
    assert instruction.status == "confirmed"  # not reversed yet
    client.process_b2c_result(
        _result_payload(reversal, out["transaction"].conversation_id, txn_id="TXN-REV"))
    reversal.refresh_from_db()
    instruction.refresh_from_db()
    assert reversal.status == "confirmed"
    assert instruction.status == "reversed"


@pytest.mark.django_db
def test_reversal_rejected_unless_confirmed():
    _, region = make_project_region()
    user = make_user()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth, status="approved")
    with pytest.raises(ProviderError):
        DarajaClient().reverse_payment(instruction, reason="x", actor=user)


@pytest.mark.django_db
def test_mpesa_reconcile_counts():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    DarajaClient().b2c_payment(instruction)
    result = mpesa_reconcile.run()
    assert result["matched_instructions"] == 1
    assert result["unmatched"] == 1  # no statement line to match against


@pytest.mark.django_db
def test_webhook_b2c_result_always_200_and_processes():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    sent = DarajaClient().b2c_payment(instruction)
    client = APIClient()
    payload = _result_payload(instruction, sent["transaction"].conversation_id)
    response = client.post("/api/v1/webhooks/mpesa/b2c-result/", payload, format="json")
    assert response.status_code == 200
    instruction.refresh_from_db()
    assert instruction.status == "confirmed"


@pytest.mark.django_db
def test_webhook_signature_verified_when_secret_set(monkeypatch):
    monkeypatch.setenv("MPESA_WEBHOOK_SECRET", "s3cret")
    client = APIClient()
    bad = client.post("/api/v1/webhooks/mpesa/b2c-result/", {"Result": {}},
                      format="json", HTTP_X_MPESA_SIGNATURE="wrong")
    assert bad.status_code == 403
    good = client.post("/api/v1/webhooks/mpesa/b2c-result/", {"Result": {}},
                       format="json", HTTP_X_MPESA_SIGNATURE="s3cret")
    assert good.status_code == 200


@pytest.mark.django_db
def test_webhook_timeout_always_200_even_on_bad_payload():
    client = APIClient()
    response = client.post("/api/v1/webhooks/mpesa/timeout/", {"junk": True}, format="json")
    assert response.status_code == 200


@pytest.mark.django_db
def test_sms_delivery_webhook_updates_notification():
    from apps.messaging.models import Notification
    from apps.messaging.services import queue_notification
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    from apps.people.models import Consent
    Consent.objects.create(youth=youth, consent_type="messaging", given=True)
    notification = queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone=youth.phone_e164,
        body_vars={"amount": "20000"}, channel="sms",
        related_type="PaymentInstruction", related_id="x")
    notification.status = "sent"
    notification.provider_ref = "mock-sms-abc123"
    notification.save(update_fields=["status", "provider_ref"])
    client = APIClient()
    response = client.post("/api/v1/webhooks/sms/delivery/",
                           {"provider_ref": "mock-sms-abc123", "status": "delivered"},
                           format="json")
    assert response.status_code == 200
    notification.refresh_from_db()
    assert notification.status == "delivered"


@pytest.mark.django_db
def test_mpesa_transaction_list_staff_only():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    instruction = _instruction(region, youth)
    DarajaClient().b2c_payment(instruction)
    client = APIClient()
    assert client.get("/api/v1/webhooks/mpesa/transactions/").status_code == 401
    staff = make_user(superuser=True)
    client.force_authenticate(user=staff)
    response = client.get("/api/v1/webhooks/mpesa/transactions/")
    assert response.status_code == 200
    assert len(response.data) == 1
    txn_id = response.data[0]["id"]
    detail = client.get(f"/api/v1/webhooks/mpesa/transactions/{txn_id}/")
    assert detail.status_code == 200
    assert detail.data["phone_last4"] == "0001"
