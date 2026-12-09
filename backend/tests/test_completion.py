"""Completion work (2026-12-09): send_mpesa_payment task, messaging +
indicator staff endpoints, Beat schedule, all-13 template seeding,
outbox handlers, reporting background jobs.
"""
import pytest
from django.conf import settings
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.models import OutboxEvent
from apps.core.tasks import OUTBOX_HANDLERS, outbox_relay
from apps.messaging.models import MessageTemplate
from tests.factories import make_project_region, make_user


@pytest.fixture
def staff():
    user = make_user(superuser=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def test_send_mpesa_payment_mock_success_and_idempotent(db):
    from apps.harvest.models import PaymentInstruction
    from apps.integrations.models import MpesaTransaction
    from apps.integrations.tasks import send_mpesa_payment
    from tests.factories import make_project_region, make_youth

    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000099")
    youth.mpesa_phone_e164 = "+254700000099"
    youth.save(update_fields=["mpesa_phone_e164"])
    instruction = PaymentInstruction.objects.create(
        code="PAY-T1", payee_type="youth", youth=youth, region=region,
        amount="1000.00", method="mpesa_b2c", status="sent",
        idempotency_key="pay-test-1")
    result = send_mpesa_payment(str(instruction.pk))
    assert result["sent"] is True
    assert MpesaTransaction.objects.filter(payment_instruction=instruction).exists()
    # Second call must not re-send.
    assert send_mpesa_payment(str(instruction.pk))["sent"] is False


def test_send_mpesa_payment_unknown_and_non_mpesa(db):
    from apps.harvest.models import PaymentInstruction
    from apps.integrations.tasks import send_mpesa_payment
    from tests.factories import make_project_region, make_youth

    _, region = make_project_region()
    youth = make_youth(region)
    instruction = PaymentInstruction.objects.create(
        code="PAY-T2", payee_type="youth", youth=youth, region=region,
        amount="500.00", method="bank", status="approved",
        idempotency_key="pay-test-2")
    assert send_mpesa_payment(str(instruction.pk))["reason"] == "not_mpesa"
    assert send_mpesa_payment("00000000-0000-0000-0000-000000000000")["reason"] == "instruction_not_found"


def test_messaging_and_indicator_endpoints(db, staff):
    _, client = staff
    for path in ("/api/v1/staff/message-templates/",
                 "/api/v1/staff/notifications/",
                 "/api/v1/staff/indicators/"):
        response = client.get(path)
        assert response.status_code == 200, (path, response.content[:200])
        assert "results" in response.json()


def test_beat_schedule_has_completion_entries(db):
    schedule = settings.CELERY_BEAT_SCHEDULE
    for key in ("payment-retry-15min", "mpesa-reconcile-hourly",
                "overdue-escalations-daily", "approval-reminders-daily",
                "indicator-snapshot-nightly"):
        assert key in schedule, key


def test_seed_creates_all_13_templates(db):
    call_command("seed_reference_data")
    assert MessageTemplate.objects.count() == 13
    # Idempotent: second run creates no duplicates.
    call_command("seed_reference_data")
    assert MessageTemplate.objects.count() == 13
    template = MessageTemplate.objects.get(key="report_due")
    assert "group" in template.variables and "due_date" in template.variables


def test_outbox_handlers_registered_and_relay_processes(db):
    assert "issue.escalated" in OUTBOX_HANDLERS
    assert "report.sent" in OUTBOX_HANDLERS
    event = OutboxEvent.objects.create(
        event_type="report.sent", aggregate_type="ReportDraft",
        aggregate_id="x", payload={})
    result = outbox_relay()
    assert result["pending"] >= 1
    event.refresh_from_db()
    assert event.processed_at is not None


def test_ai_report_draft_task_and_indicator_snapshot(db):
    from apps.reporting.models import Indicator
    from apps.reporting.tasks import ai_report_draft, indicator_snapshot

    _, region = make_project_region()
    user = make_user(email="pm@example.org", username="pm")
    Indicator.objects.create(code="youths_registered", name="Youths registered",
                             source_query_key="youths_registered")
    result = ai_report_draft("management", "2027-01-01", "2027-03-31",
                             region_id=str(region.pk), prepared_by_id=str(user.pk))
    assert result["drafted"] is True
    assert result["status"] == "draft"
    snapshot = indicator_snapshot()
    assert snapshot["indicators"] == 1
    assert snapshot["computed"] >= 2
