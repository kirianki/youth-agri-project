"""End-to-end youth flow: token -> me -> forms -> obligations -> config ->
submit -> media upload -> sync batch, all over HTTP with a youth token.
"""
import base64
import uuid
from datetime import date, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.services import issue_credential, issue_youth_token
from apps.forms.models import FormAssignment, FormDefinition, FormVersion, ReportingObligation
from apps.people.models import GroupMembership
from tests.factories import make_group, make_project_region, make_youth

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

SCHEMA = {"sections": [{"title": "Crop", "questions": [
    {"key": "crop_height_cm", "type": "number", "label": "Height", "required": True},
    {"key": "photo", "type": "photo", "label": "Crop photo", "required": True},
]}]}


@pytest.mark.django_db
def test_youth_e2e_full_flow(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    client = APIClient()
    _, region = make_project_region()
    group = make_group(region)
    youth = make_youth(region, phone="+254700000077")
    GroupMembership.objects.create(group=group, youth=youth, role="chair")

    definition = FormDefinition.objects.create(
        slug="crop-report", title_en="Crop report", purpose="crop_report")
    version = FormVersion.objects.create(
        definition=definition, version_no=1, schema=SCHEMA, status="published")
    assignment = FormAssignment.objects.create(
        form_version=version, scope_type="group", group=group, region=region,
        starts_on=date(2026, 1, 1), schedule_rule={"frequency": "weekly", "grace_days": 3})
    obligation = ReportingObligation.objects.create(
        assignment=assignment, region=region, group=group,
        due_date=date(2027, 3, 1), grace_until=date(2027, 3, 4), status="due")

    # Youth logs in with PIN and gets a token over HTTP.
    cred = issue_credential(username="group-001", pin="5678", owner_type="group", group=group)
    login = client.post("/api/v1/youth/auth/token/",
                        {"username": "group-001", "pin": "5678",
                         "device_uuid": str(uuid.uuid4())}, format="json")
    assert login.status_code == 200, login.content
    raw = login.json()["token"]
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")

    me = client.get("/api/v1/youth/me/")
    assert me.status_code == 200 and me.json()["group"]["code"] == group.code
    assert me.json()["active_obligations_count"] == 1

    forms = client.get("/api/v1/youth/forms/")
    assert len(forms.json()) == 1
    assert forms.json()[0]["form_version_id"] == str(version.pk)

    obligations = client.get("/api/v1/youth/obligations/")
    assert len(obligations.json()) == 1

    config = client.get("/api/v1/youth/config/")
    assert config.status_code == 200
    assert config.json()["group_members"][0]["youth_code"] == youth.code

    submission_id = str(uuid.uuid4())
    created = client.post("/api/v1/youth/submissions/", {
        "id": submission_id, "form_version": str(version.pk),
        "obligation": str(obligation.pk), "observed_on": "2027-03-01",
        "answers": {"crop_height_cm": 120},
    }, format="json", HTTP_IDEMPOTENCY_KEY="e2e-1")
    assert created.status_code == 201, created.content
    assert created.json()["status"] == "received_media_pending"

    media = client.post(f"/api/v1/youth/submissions/{submission_id}/media/",
                        {"file": SimpleUploadedFile("photo.png", PNG_1X1, content_type="image/png"),
                         "question_key": "photo"}, format="multipart")
    assert media.status_code == 201, media.content
    obligation.refresh_from_db()
    assert obligation.status == "submitted"

    # A second report arrives later via the offline sync batch endpoint.
    batch = client.post("/api/v1/youth/sync/", {
        "device_uuid": str(uuid.uuid4()),
        "items": [{
            "id": str(uuid.uuid4()), "form_version": str(version.pk),
            "observed_on": "2027-03-08",
            "answers": {"crop_height_cm": 135, "photo": "pending"},
        }],
    }, format="json")
    assert batch.status_code == 200, batch.content
    assert batch.json()["accepted_count"] == 1
    assert batch.json()["rejected_count"] == 0

    listed = client.get("/api/v1/youth/submissions/")
    assert len(listed.json()) == 2
    # The token issued over HTTP also works for the sync endpoint (above).
    assert issue_youth_token  # sanity: service import used by fixtures elsewhere
