"""Reporting tests: indicator queries, AI drafts (figures locked, fail
closed), maker-checker sign-off, send gating."""
import re
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.services import InvalidTransition
from apps.forms.models import ReportingObligation, Submission
from apps.reporting.models import Indicator, ReportDraft
from apps.reporting.services import (
    AiAdapterError, AiReportAdapter, compute_indicator_values,
    generate_report_draft, sign_off_report, send_report,
)
from tests.factories import (
    make_form_assignment, make_group, make_lot, make_project_region,
    make_season_crop, make_user, make_youths,
)

_NUMBER_RE = re.compile(r"\d[\d,]*\.?\d*")


def _indicator(code, key):
    return Indicator.objects.create(code=code, name=code, source_query_key=key)


@pytest.mark.django_db
def test_compute_indicator_values_counts():
    _, region = make_project_region()
    make_youths(region, 3)
    group = make_group(region)
    group.status = "active"
    group.save(update_fields=["status"])
    assert compute_indicator_values(_indicator("youths_registered", "youths_registered"),
                                    region)["value"] == 3
    assert compute_indicator_values(_indicator("groups_active", "groups_active"),
                                    region)["value"] == 1
    assert compute_indicator_values(_indicator("harvest_kg", "harvest_kg"),
                                    region)["value"] == Decimal("0")


@pytest.mark.django_db
def test_compute_indicator_values_harvest_and_on_time():
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    make_lot(user, region, season_crop, group=group)  # net 800 kg graded
    assert compute_indicator_values(_indicator("harvest_kg", "harvest_kg"),
                                    region)["value"] == Decimal("800")
    _, _, assignment = make_form_assignment(region)
    _, version, _ = make_form_assignment(region, slug="crop-report-2")
    submission = Submission.objects.create(
        form_version=version, region=region, status="accepted",
        observed_on=date(2027, 3, 1), received_at=timezone.now())
    ReportingObligation.objects.create(
        assignment=assignment, region=region, group=group,
        due_date=date(2027, 3, 10), grace_until=date(2027, 3, 13),
        status="accepted", submission=submission)
    pct = compute_indicator_values(
        _indicator("reports_on_time_pct", "reports_on_time_pct"), region)
    assert pct["value"] == Decimal("100.00")
    assert compute_indicator_values(
        _indicator("reports_submitted", "reports_submitted"), region)["value"] == 1


@pytest.mark.django_db
def test_compute_indicator_unknown_key_raises():
    _, region = make_project_region()
    with pytest.raises(ValueError):
        compute_indicator_values(_indicator("nope", "no_such_query"), region)


@pytest.mark.django_db
def test_ai_draft_figures_locked_narrative_only_uses_system_figures():
    user = make_user()
    _, region = make_project_region()
    make_youths(region, 3)
    draft = generate_report_draft(
        report_type="donor", period_start=date(2027, 1, 1),
        period_end=date(2027, 3, 31), region=region, prepared_by=user)
    assert draft.status == "draft"
    assert draft.figures["youths_registered"]["value"] == "3"
    assert draft.figures["youths_trained"]["value"] == "0"
    assert draft.narrative  # mock template narrative
    allowed = set()
    for result in draft.figures.values():
        allowed.add(result["value"])
        allowed.update(result.get("by_region", {}).values())
    for token in _NUMBER_RE.findall(draft.narrative):
        normalised = str(Decimal(token.replace(",", "")).normalize())
        assert (token in allowed or token.replace(",", "") in allowed
                or normalised in {str(Decimal(v).normalize()) for v in allowed}), token


@pytest.mark.django_db
def test_ai_failure_fails_closed():
    user = make_user()
    _, region = make_project_region()

    class BrokenAdapter:
        model_name = "broken"
        def generate_narrative(self, figures, report_type, language="en"):
            raise AiAdapterError("provider down")

    draft = generate_report_draft(
        report_type="management", period_start=date(2027, 1, 1),
        period_end=date(2027, 3, 31), region=region, prepared_by=user,
        ai_adapter=BrokenAdapter())
    assert draft.status == "draft"
    assert draft.narrative == ""
    assert draft.figures["youths_registered"]["value"] == "0"  # figures still locked
    assert draft.prompt_log["status"] == "error"
    assert "provider down" in draft.prompt_log["error"]


@pytest.mark.django_db
def test_ai_hallucinated_figure_falls_back_to_template(monkeypatch):
    adapter = AiReportAdapter(mock_mode=False, provider_url="http://example.invalid",
                              provider_key="key")

    class FakeResponse:
        status_code = 200
        def json(self):
            return {"narrative": "A great quarter: 99999 youths registered and 42 groups active."}

    monkeypatch.setattr("requests.post", lambda *a, **k: FakeResponse())
    figures = {"youths_registered": {"value": "3", "by_region": {}},
               "groups_active": {"value": "1", "by_region": {}},
               "youths_trained": {"value": "0", "by_region": {}},
               "reports_submitted": {"value": "0", "by_region": {}},
               "reports_on_time_pct": {"value": "0", "by_region": {}},
               "harvest_kg": {"value": "0", "by_region": {}},
               "settlement_paid_kes": {"value": "0", "by_region": {}},
               "stock_value": {"value": "0", "by_region": {}}}
    narrative = adapter.generate_narrative(figures, "donor")
    assert "99999" not in narrative
    assert "42" not in narrative
    assert "3 registered youths" in narrative


@pytest.mark.django_db
def test_sign_off_maker_checker():
    preparer = make_user(email="prep@example.org", username="prep")
    signer = make_user(email="sign@example.org", username="sign")
    _, region = make_project_region()
    draft = generate_report_draft(
        report_type="donor", period_start=date(2027, 1, 1),
        period_end=date(2027, 3, 31), region=region, prepared_by=preparer)
    with pytest.raises(InvalidTransition):
        sign_off_report(draft, preparer)
    signed = sign_off_report(draft, signer)
    assert signed.status == "signed_off"
    assert signed.signed_off_by == signer
    assert signed.signed_off_at is not None


@pytest.mark.django_db
def test_send_only_from_signed_off():
    preparer = make_user(email="prep@example.org", username="prep")
    signer = make_user(email="sign@example.org", username="sign")
    _, region = make_project_region()
    draft = generate_report_draft(
        report_type="donor", period_start=date(2027, 1, 1),
        period_end=date(2027, 3, 31), region=region, prepared_by=preparer)
    with pytest.raises(InvalidTransition):
        send_report(draft, signer)
    sign_off_report(draft, signer)
    sent = send_report(draft, signer)
    assert sent.status == "sent"
    assert sent.sent_at is not None
    from apps.core.models import OutboxEvent
    assert OutboxEvent.objects.filter(
        event_type="report.sent", aggregate_id=str(draft.pk)).exists()
    with pytest.raises(InvalidTransition):
        send_report(draft, signer)  # already sent


@pytest.mark.django_db
def test_report_draft_api_generate_signoff_send():
    from rest_framework.test import APIClient
    preparer = make_user(email="prep@example.org", username="prep", superuser=True)
    signer = make_user(email="sign@example.org", username="sign", superuser=True)
    _, region = make_project_region()
    client = APIClient()
    client.force_authenticate(user=preparer)
    response = client.post("/api/v1/staff/report-drafts/generate/",
                           {"report_type": "management", "period_start": "2027-01-01",
                            "period_end": "2027-03-31", "region": str(region.pk)},
                           format="json")
    assert response.status_code == 201, response.data
    draft_id = response.data["id"]
    # Preparer cannot sign off.
    assert client.post(f"/api/v1/staff/report-drafts/{draft_id}/sign-off/").status_code == 400
    client.force_authenticate(user=signer)
    assert client.post(f"/api/v1/staff/report-drafts/{draft_id}/sign-off/").status_code == 200
    response = client.post(f"/api/v1/staff/report-drafts/{draft_id}/send/")
    assert response.status_code == 200
    assert response.data["status"] == "sent"
