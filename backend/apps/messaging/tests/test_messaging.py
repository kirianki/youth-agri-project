"""Messaging tests: templates, consent gating, dedupe, sending, reminders, USSD."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.forms.models import ReportingObligation
from apps.messaging.models import Notification
from apps.messaging.services import (
    MissingTemplateVariable, queue_notification, render_template,
    send_queued_notifications, ussd_session_handler,
)
from apps.messaging.tasks import send_due_reminders
from apps.people.models import Consent
from tests.factories import (
    make_form_assignment, make_group, make_project_region, make_user, make_youth,
)


def _consented_youth(region, phone="+254700000001", language="en"):
    youth = make_youth(region, phone=phone)
    youth.preferred_language = language
    youth.save(update_fields=["preferred_language"])
    Consent.objects.create(youth=youth, consent_type="messaging", given=True)
    return youth


@pytest.mark.django_db
def test_render_template_en_and_sw():
    en = render_template("report_due", {"group": "Group 1", "due_date": "2027-03-10"})
    assert "Group 1" in en and "2027-03-10" in en
    sw = render_template("report_due", {"group": "Group 1", "due_date": "2027-03-10"},
                         language="sw")
    assert "Kumbusho" in sw and "Group 1" in sw


@pytest.mark.django_db
def test_render_template_missing_variable_raises():
    with pytest.raises(MissingTemplateVariable):
        render_template("report_due", {"group": "Group 1"})


@pytest.mark.django_db
def test_render_template_unknown_key_raises():
    from apps.messaging.services import TemplateNotFound
    with pytest.raises(TemplateNotFound):
        render_template("no_such_template", {})


@pytest.mark.django_db
def test_consent_opt_out_blocks_youth_sms():
    _, region = make_project_region()
    youth = make_youth(region, phone="+254700000001")
    # No consent row at all -> skipped.
    assert queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone=youth.phone_e164,
        body_vars={"amount": "5000"}, channel="sms",
        related_type="PaymentInstruction", related_id="1") is None
    assert Notification.objects.count() == 0
    # Withdrawn consent -> skipped.
    Consent.objects.create(youth=youth, consent_type="messaging", given=True,
                           withdrawn_at=timezone.now())
    assert queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone=youth.phone_e164,
        body_vars={"amount": "5000"}, channel="sms",
        related_type="PaymentInstruction", related_id="1") is None
    assert Notification.objects.count() == 0


@pytest.mark.django_db
def test_queue_notification_with_consent_and_dedupe():
    _, region = make_project_region()
    youth = _consented_youth(region)
    first = queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone=youth.phone_e164,
        body_vars={"amount": "5000"}, channel="sms",
        related_type="PaymentInstruction", related_id="1")
    assert first is not None and first.status == "queued"
    assert first.phone_last4 == "0001"
    assert "5000" in first.body
    second = queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone=youth.phone_e164,
        body_vars={"amount": "5000"}, channel="sms",
        related_type="PaymentInstruction", related_id="1")
    assert second.pk == first.pk
    assert Notification.objects.count() == 1


@pytest.mark.django_db
def test_queue_notification_uses_youth_preferred_language():
    _, region = make_project_region()
    youth = _consented_youth(region, language="sw")
    notification = queue_notification(
        template_key="submission_accepted", recipient_type="youth",
        recipient_id=str(youth.pk), body_vars={"group": "Group 1"},
        channel="sms", related_type="Submission", related_id="9")
    assert "Asante" in notification.body


@pytest.mark.django_db
def test_send_queued_notifications_mock_sends():
    _, region = make_project_region()
    youth = _consented_youth(region)
    queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone=youth.phone_e164,
        body_vars={"amount": "5000"}, channel="sms",
        related_type="PaymentInstruction", related_id="1")
    result = send_queued_notifications()
    assert result["sent"] == 1
    notification = Notification.objects.get()
    assert notification.status == "sent"
    assert notification.provider_ref.startswith("mock-sms-")
    assert notification.sent_at is not None


@pytest.mark.django_db
def test_send_queued_notifications_fails_after_three_attempts():
    _, region = make_project_region()
    youth = _consented_youth(region)
    # Youth with consent but no phone on file: send cannot resolve a number.
    youth.phone_e164 = ""
    youth.save(update_fields=["phone_e164"])
    queue_notification(
        template_key="payment_sent", recipient_type="youth",
        recipient_id=str(youth.pk), phone="",
        body_vars={"amount": "5000"}, channel="sms",
        related_type="PaymentInstruction", related_id="1")
    for _ in range(3):
        send_queued_notifications()
    notification = Notification.objects.get()
    assert notification.status == "failed"


def _obligation(region, assignment, youth, due_in_days, status="upcoming"):
    today = timezone.localdate()
    return ReportingObligation.objects.create(
        assignment=assignment, region=region, youth=youth,
        due_date=today + timedelta(days=due_in_days),
        grace_until=today + timedelta(days=due_in_days + 3), status=status)


@pytest.mark.django_db
def test_due_reminder_generation_and_dedupe():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    assignment.schedule_rule = {"reminder_offsets_days": [2]}
    assignment.save(update_fields=["schedule_rule"])
    youth = _consented_youth(region)
    _obligation(region, assignment, youth, due_in_days=2)
    first = send_due_reminders.run()
    assert first["queued"] == 1
    assert Notification.objects.count() == 1
    notification = Notification.objects.get()
    assert notification.template.key == "report_due"
    assert notification.status == "sent"  # task sends the queue in the same run
    second = send_due_reminders.run()
    assert second["queued"] == 0
    assert second["duplicates"] == 1
    assert Notification.objects.count() == 1


@pytest.mark.django_db
def test_overdue_reminder_uses_overdue_template():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    youth = _consented_youth(region)
    _obligation(region, assignment, youth, due_in_days=-3, status="overdue")
    result = send_due_reminders.run()
    assert result["queued"] == 1
    assert Notification.objects.get().template.key == "report_overdue"


@pytest.mark.django_db
def test_due_reminder_skipped_without_consent():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    youth = make_youth(region, phone="+254700000001")  # no consent row
    _obligation(region, assignment, youth, due_in_days=2)
    result = send_due_reminders.run()
    assert result["queued"] == 0
    assert result["no_consent"] == 1
    assert Notification.objects.count() == 0


@pytest.mark.django_db
def test_ussd_main_menu_and_report_status():
    assert ussd_session_handler("s1", "+254700000001", "").startswith("CON")
    assert "1. Report status" in ussd_session_handler("s1", "+254700000001", "")
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    youth = _consented_youth(region)
    _obligation(region, assignment, youth, due_in_days=2)
    reply = ussd_session_handler("s1", "+254700000001", "1")
    assert reply.startswith("END")
    assert "status: upcoming" in reply


@pytest.mark.django_db
def test_ussd_unknown_number_and_invalid_choice():
    assert "No record" in ussd_session_handler("s1", "+254799999999", "1")
    assert ussd_session_handler("s1", "+254700000001", "9").startswith("END")
    assert "Invalid choice" in ussd_session_handler("s1", "+254700000001", "9")


@pytest.mark.django_db
def test_ussd_confirm_receipt_flow():
    from apps.inputs.models import InputDistribution
    from tests.factories import make_allocation, make_parcel_plot, make_season_crop, make_site_store
    _, region = make_project_region()
    project_region = region.project
    season_crop = make_season_crop(project_region, region)
    parcel, plot = make_parcel_plot(region)
    group = make_group(region)
    allocation = make_allocation(plot, season_crop, region, group=group)
    site, store, item = make_site_store(region)
    user = make_user()
    dist = InputDistribution.objects.create(
        code="DIST-1", region=region, season_crop=season_crop,
        plot_allocation=allocation, group=group, store=store, issued_by=user)
    assert ussd_session_handler("s1", "+254700000001", "2").startswith("CON")
    reply = ussd_session_handler("s1", "+254700000001", "2*DIST-1")
    assert reply.startswith("END") and "DIST-1" in reply
    assert "not recognised" in ussd_session_handler("s1", "+254700000001", "2*NOPE")
