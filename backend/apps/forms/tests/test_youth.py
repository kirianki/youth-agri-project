"""Youth API tests: token scoping, me/forms/obligations/config, submissions,
media upload, schedule expansion and obligation generation.
"""
import base64
import uuid
from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.services import issue_credential, issue_youth_token
from apps.forms.models import FormAssignment, FormDefinition, FormVersion, ReportingObligation
from apps.forms.services import expand_schedule_rule, generate_obligations
from apps.people.models import GroupMembership
from tests.factories import (
    make_group, make_project_region, make_season_crop, make_user, make_youth,
)

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

SCHEMA = {"sections": [{"title": "Crop", "questions": [
    {"key": "crop_height_cm", "type": "number", "label": "Crop height (cm)",
     "required": True, "min": 0, "max": 300},
    {"key": "crop_condition", "type": "single_choice", "label": "Condition",
     "required": True, "choices": ["good", "fair", "poor"]},
    {"key": "notes", "type": "text", "label": "Notes", "required": False},
    {"key": "pest_seen", "type": "boolean", "label": "Pests seen", "required": False},
    {"key": "pest_detail", "type": "text", "label": "Pest detail", "required": True,
     "relevant_when": {"question": "pest_seen", "equals": True}},
    {"key": "photo", "type": "photo", "label": "Crop photo", "required": True},
]}]}

VALID_ANSWERS = {"crop_height_cm": 120, "crop_condition": "good", "pest_seen": False}


def _make_version(region, schema=None, status="published", slug="crop-report"):
    definition = FormDefinition.objects.create(
        slug=f"{slug}-{uuid.uuid4().hex[:8]}", title_en="Crop report", purpose="crop_report")
    return FormVersion.objects.create(
        definition=definition, version_no=1, schema=schema if schema is not None else SCHEMA,
        status=status)


def _make_assignment(region, version=None, scope_type="region", group=None, youth=None,
                     season_crop=None, schedule_rule=None):
    version = version or _make_version(region)
    return FormAssignment.objects.create(
        form_version=version, scope_type=scope_type, region=region, group=group,
        youth=youth, season_crop=season_crop,
        starts_on=date(2026, 1, 1), schedule_rule=schedule_rule or {"frequency": "weekly"})


def _make_obligation(assignment, region, group=None, youth=None, due=None, status="due"):
    due = due or date(2027, 3, 1)
    return ReportingObligation.objects.create(
        assignment=assignment, region=region, group=group, youth=youth,
        due_date=due, grace_until=due + timedelta(days=3), status=status)


def _group_cred(region, group=None, pin="5678"):
    group = group or make_group(region)
    cred = issue_credential(username=f"group-{uuid.uuid4().hex[:8]}", pin=pin,
                            owner_type="group", group=group)
    _, raw = issue_youth_token(cred, pin, uuid.uuid4())
    return group, cred, raw


def _youth_cred(region, youth=None, pin="1234"):
    youth = youth or make_youth(region)
    cred = issue_credential(username=f"youth-{uuid.uuid4().hex[:8]}", pin=pin,
                            owner_type="individual", youth=youth)
    _, raw = issue_youth_token(cred, pin, uuid.uuid4())
    return youth, cred, raw


@pytest.fixture
def client():
    return APIClient()


def _auth(client, raw):
    client.credentials(HTTP_AUTHORIZATION=f"Youth {raw}")


def _payload(version, **overrides):
    body = {"id": str(uuid.uuid4()), "form_version": str(version.pk),
            "observed_on": "2027-03-01", "answers": dict(VALID_ANSWERS)}
    body.update(overrides)
    return body


def _staff_token(client):
    staff = make_user(email="staff@example.org", username="staff")
    resp = client.post("/api/v1/auth/login/",
                       {"email": "staff@example.org", "password": "password123"}, format="json")
    assert resp.status_code == 200, resp.content
    return resp.json()["access"]


# ------------------------------------------------------------------ scoping
@pytest.mark.django_db
def test_staff_token_gets_401_or_403_on_youth_endpoints(client):
    _, region = make_project_region()
    token = _staff_token(client)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    for path in ("/api/v1/youth/me/", "/api/v1/youth/forms/", "/api/v1/youth/obligations/",
                 "/api/v1/youth/config/", "/api/v1/youth/submissions/"):
        resp = client.get(path)
        assert resp.status_code in (401, 403), (path, resp.status_code)


@pytest.mark.django_db
def test_no_token_gets_401(client):
    assert client.get("/api/v1/youth/me/").status_code == 401


@pytest.mark.django_db
def test_group_credential_cannot_see_other_groups_forms(client):
    _, region = make_project_region()
    group_a, _, raw_a = _group_cred(region)
    group_b, _, raw_b = _group_cred(region)
    _make_assignment(region, scope_type="group", group=group_b)
    _make_assignment(region, scope_type="region")  # visible to both
    _auth(client, raw_a)
    resp = client.get("/api/v1/youth/forms/")
    assert resp.status_code == 200, resp.content
    assert len(resp.json()) == 1
    assert resp.json()[0]["scope_type"] == "region"
    _auth(client, raw_b)
    assert len(client.get("/api/v1/youth/forms/").json()) == 2


@pytest.mark.django_db
def test_individual_credential_sees_only_own_obligations_and_submissions(client):
    _, region = make_project_region()
    youth_a, _, raw_a = _youth_cred(region)
    youth_b, _, raw_b = _youth_cred(region)
    version = _make_version(region)
    assignment = _make_assignment(region, version=version, scope_type="youth", youth=youth_b)
    _make_obligation(assignment, region, youth=youth_b)
    _auth(client, raw_a)
    assert client.get("/api/v1/youth/obligations/").json() == []
    assert client.get("/api/v1/youth/submissions/").json() == []
    _auth(client, raw_b)
    assert len(client.get("/api/v1/youth/obligations/").json()) == 1


@pytest.mark.django_db
def test_youth_forms_only_published(client):
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    _make_version(region, status="draft")
    _make_assignment(region, version=_make_version(region, status="draft"))
    _make_assignment(region, version=_make_version(region, status="published"))
    _auth(client, raw)
    resp = client.get("/api/v1/youth/forms/")
    assert len(resp.json()) == 1
    assert resp.json()[0]["version_no"] == 1


# ---------------------------------------------------------------- happy paths
@pytest.mark.django_db
def test_me_forms_obligations_config_happy_paths(client):
    _, region = make_project_region()
    group, _, raw = _group_cred(region)
    youth = make_youth(region, phone="+254700000099")
    GroupMembership.objects.create(group=group, youth=youth, role="member")
    version = _make_version(region)
    assignment = _make_assignment(region, version=version)
    _make_obligation(assignment, region, group=group, status="due")
    _auth(client, raw)

    me = client.get("/api/v1/youth/me/")
    assert me.status_code == 200
    assert me.json()["username"].startswith("group-")
    assert me.json()["owner_type"] == "group"
    assert me.json()["group"]["code"] == group.code
    assert me.json()["region"]["code"] == region.code
    assert me.json()["active_obligations_count"] == 1

    forms = client.get("/api/v1/youth/forms/")
    assert len(forms.json()) == 1
    assert forms.json()[0]["schema"] == SCHEMA
    assert forms.json()[0]["assignment_id"]
    assert forms.json()[0]["schedule_rule"] == {"frequency": "weekly"}

    obligations = client.get("/api/v1/youth/obligations/?status=due")
    assert len(obligations.json()) == 1
    assert client.get("/api/v1/youth/obligations/?status=submitted").json() == []
    assert client.get("/api/v1/youth/obligations/?due_before=2027-02-01").json() == []

    config = client.get("/api/v1/youth/config/")
    assert config.status_code == 200
    data = config.json()
    assert data["reference_version"] is None  # no config versions seeded
    assert data["group_members"][0]["youth_code"] == youth.code
    assert data["reporting"]["frequency"] == "weekly"
    assert data["reporting"]["grace_days"] == 3
    assert data["settlement_summary"]["count"] == 0
    assert "phone" not in str(data["group_members"])


@pytest.mark.django_db
def test_individual_me_returns_youth(client):
    _, region = make_project_region()
    youth, _, raw = _youth_cred(region)
    _auth(client, raw)
    me = client.get("/api/v1/youth/me/").json()
    assert me["owner_type"] == "individual"
    assert me["youth"]["code"] == youth.code
    assert "group" not in me


# --------------------------------------------------------------- submissions
@pytest.mark.django_db
def test_submission_create_duplicate_same_hash_200_and_diff_hash_409(client):
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    version = _make_version(region)
    _auth(client, raw)
    body = _payload(version)
    first = client.post("/api/v1/youth/submissions/", body, format="json",
                        HTTP_IDEMPOTENCY_KEY="k-1")
    assert first.status_code == 201, first.content
    assert first.json()["status"] == "received_media_pending"  # required photo missing
    second = client.post("/api/v1/youth/submissions/", body, format="json",
                         HTTP_IDEMPOTENCY_KEY="k-2")
    assert second.status_code == 200, second.content
    assert second.json()["id"] == first.json()["id"]
    changed = _payload(version, id=body["id"])
    changed["answers"] = dict(VALID_ANSWERS, crop_height_cm=150)
    third = client.post("/api/v1/youth/submissions/", changed, format="json",
                        HTTP_IDEMPOTENCY_KEY="k-3")
    assert third.status_code == 409, third.content


@pytest.mark.django_db
def test_submission_requires_idempotency_key(client):
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    version = _make_version(region)
    _auth(client, raw)
    resp = client.post("/api/v1/youth/submissions/", _payload(version), format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_submission_unknown_form_version_rejected(client):
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    _auth(client, raw)
    resp = client.post("/api/v1/youth/submissions/",
                       _payload(_make_version(region), form_version=str(uuid.uuid4())),
                       format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
def test_submission_obligation_of_other_group_rejected(client):
    _, region = make_project_region()
    _, _, raw_a = _group_cred(region)
    group_b, _, _ = _group_cred(region)
    version = _make_version(region)
    assignment = _make_assignment(region, version=version)
    obligation = _make_obligation(assignment, region, group=group_b)
    _auth(client, raw_a)
    resp = client.post("/api/v1/youth/submissions/",
                       _payload(version, obligation=str(obligation.pk)),
                       format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
def test_submission_invalid_answers_rejected_per_question(client):
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    version = _make_version(region)
    _auth(client, raw)
    bad = _payload(version, answers={
        "crop_height_cm": 999, "crop_condition": "great",
        "pest_seen": True,  # makes pest_detail required, but it is missing
    })
    resp = client.post("/api/v1/youth/submissions/", bad, format="json",
                       HTTP_IDEMPOTENCY_KEY="k-1")
    assert resp.status_code == 400, resp.content
    fields = resp.json()["error"]["fields"]
    assert "crop_height_cm" in fields
    assert "crop_condition" in fields
    assert "pest_detail" in fields
    # relevant_when skip: pest_seen False means pest_detail is not required.
    ok = _payload(version, answers=dict(VALID_ANSWERS, photo="ref-1"))
    resp = client.post("/api/v1/youth/submissions/", ok, format="json",
                       HTTP_IDEMPOTENCY_KEY="k-2")
    assert resp.status_code == 201, resp.content
    assert resp.json()["status"] == "received"  # photo answer given


@pytest.mark.django_db
def test_submission_links_obligation_and_since_filter(client):
    _, region = make_project_region()
    group, _, raw = _group_cred(region)
    version = _make_version(region)
    assignment = _make_assignment(region, version=version)
    obligation = _make_obligation(assignment, region, group=group)
    _auth(client, raw)
    resp = client.post("/api/v1/youth/submissions/",
                       _payload(version, obligation=str(obligation.pk),
                                answers=dict(VALID_ANSWERS, photo="ref-1")),
                       format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    assert resp.status_code == 201, resp.content
    obligation.refresh_from_db()
    assert obligation.status == "submitted"
    assert str(obligation.submission_id) == resp.json()["id"]
    listed = client.get("/api/v1/youth/submissions/").json()
    assert len(listed) == 1
    future = client.get("/api/v1/youth/submissions/?since=2999-01-01T00:00:00Z").json()
    assert future == []


# --------------------------------------------------------------------- media
@pytest.mark.django_db
def test_media_upload_completes_pending_submission(client, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    _, region = make_project_region()
    group, _, raw = _group_cred(region)
    version = _make_version(region)
    assignment = _make_assignment(region, version=version)
    obligation = _make_obligation(assignment, region, group=group)
    _auth(client, raw)
    created = client.post("/api/v1/youth/submissions/",
                          _payload(version, obligation=str(obligation.pk)),
                          format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    assert created.status_code == 201
    submission_id = created.json()["id"]
    assert created.json()["status"] == "received_media_pending"
    obligation.refresh_from_db()
    assert obligation.status == "due"  # not submitted until photos complete

    from django.core.files.uploadedfile import SimpleUploadedFile
    upload = SimpleUploadedFile("photo.png", PNG_1X1, content_type="image/png")
    resp = client.post(f"/api/v1/youth/submissions/{submission_id}/media/",
                       {"file": upload, "question_key": "photo"}, format="multipart")
    assert resp.status_code == 201, resp.content
    assert resp.json()["upload_status"] == "complete"
    assert resp.json()["exif_stripped"] is False  # Pillow not installed; not claimed
    assert resp.json()["file"].startswith("youth_media/")
    from apps.forms.models import Submission
    submission = Submission.objects.get(pk=submission_id)
    assert submission.status == "received"
    obligation.refresh_from_db()
    assert obligation.status == "submitted"

    # Re-upload of the same bytes is idempotent.
    again = SimpleUploadedFile("photo.png", PNG_1X1, content_type="image/png")
    dup = client.post(f"/api/v1/youth/submissions/{submission_id}/media/",
                      {"file": again, "question_key": "photo"}, format="multipart")
    assert dup.status_code == 200
    assert dup.json()["id"] == resp.json()["id"]


@pytest.mark.django_db
def test_media_invalid_type_and_size_rejected(client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    version = _make_version(region)
    _auth(client, raw)
    created = client.post("/api/v1/youth/submissions/", _payload(version),
                          format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    submission_id = created.json()["id"]
    from django.core.files.uploadedfile import SimpleUploadedFile
    bad = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
    resp = client.post(f"/api/v1/youth/submissions/{submission_id}/media/",
                       {"file": bad, "question_key": "photo"}, format="multipart")
    assert resp.status_code == 400
    big = SimpleUploadedFile("big.png", b"\x00" * (10 * 1024 * 1024 + 1),
                             content_type="image/png")
    resp = client.post(f"/api/v1/youth/submissions/{submission_id}/media/",
                       {"file": big, "question_key": "photo"}, format="multipart")
    assert resp.status_code == 413


@pytest.mark.django_db
def test_media_init_and_complete_aliases(client):
    _, region = make_project_region()
    _, _, raw = _group_cred(region)
    version = _make_version(region)
    _auth(client, raw)
    created = client.post("/api/v1/youth/submissions/", _payload(version),
                          format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    submission_id = created.json()["id"]
    init = client.post("/api/v1/youth/media/init/",
                       {"submission_id": submission_id, "question_key": "photo",
                        "sha256": "a" * 64, "content_type": "image/jpeg", "size_bytes": 123},
                       format="json")
    assert init.status_code == 201, init.content
    assert init.json()["upload_status"] == "pending"
    complete = client.post(f"/api/v1/youth/media/{init.json()['id']}/complete/",
                           {"sha256": "a" * 64}, format="json")
    assert complete.status_code == 200
    assert complete.json()["upload_status"] == "complete"
    from apps.forms.models import Submission
    assert Submission.objects.get(pk=submission_id).status == "received"


# ------------------------------------------------------- schedule expansion
@pytest.mark.django_db
def test_expand_weekly_fortnightly_monthly():
    _, region = make_project_region()
    anchor = date(2027, 1, 4)  # a Monday
    weekly = _make_assignment(region, schedule_rule={
        "frequency": "weekly", "anchor_date": "2027-01-04", "grace_days": 3})
    dates = [d["due_date"] for d in expand_schedule_rule(
        weekly, date(2027, 1, 1), date(2027, 1, 31))]
    assert dates == [date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18), date(2027, 1, 25)]
    assert expand_schedule_rule(weekly, date(2027, 1, 1), date(2027, 1, 31))[0]["grace_until"] == date(2027, 1, 7)

    fortnightly = _make_assignment(region, schedule_rule={
        "frequency": "fortnightly", "anchor_date": "2027-01-04", "grace_days": 2})
    dates = [d["due_date"] for d in expand_schedule_rule(
        fortnightly, date(2027, 1, 1), date(2027, 2, 28))]
    assert dates == [date(2027, 1, 4), date(2027, 1, 18), date(2027, 2, 1), date(2027, 2, 15)]

    monthly = _make_assignment(region, schedule_rule={
        "frequency": "monthly", "anchor_date": "2027-01-31", "grace_days": 5})
    dates = [d["due_date"] for d in expand_schedule_rule(
        monthly, date(2027, 1, 1), date(2027, 4, 30))]
    assert dates == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30)]


@pytest.mark.django_db
def test_expand_growth_stage_uses_crop_calendar():
    _, region = make_project_region()
    season_crop = make_season_crop(_, region)
    from apps.seasons.models import CropCalendarEntry, GrowthStage
    stage = GrowthStage.objects.create(crop=season_crop.crop, name="Germination", sequence=1)
    CropCalendarEntry.objects.create(season_crop=season_crop, growth_stage=stage,
                                     expected_start=date(2027, 3, 10), expected_end=date(2027, 3, 20))
    CropCalendarEntry.objects.create(season_crop=season_crop, growth_stage=stage,
                                     expected_start=date(2027, 4, 5), expected_end=date(2027, 4, 15))
    assignment = _make_assignment(region, scope_type="season_crop", season_crop=season_crop,
                                  schedule_rule={"frequency": "growth_stage", "grace_days": 2})
    dates = [d["due_date"] for d in expand_schedule_rule(
        assignment, date(2027, 3, 1), date(2027, 5, 1))]
    assert dates == [date(2027, 3, 10), date(2027, 4, 5)]


@pytest.mark.django_db
def test_generate_obligations_idempotent():
    _, region = make_project_region()
    group = make_group(region)
    assignment = _make_assignment(region, scope_type="group", group=group,
                                  schedule_rule={"frequency": "weekly",
                                                 "anchor_date": str(timezone.now().date()),
                                                 "grace_days": 3})
    start = timezone.now().date()
    first = generate_obligations(assignment, days_ahead=14, start_date=start)
    assert first == 3  # today, +7, +14
    second = generate_obligations(assignment, days_ahead=14, start_date=start)
    assert second == 0
    assert ReportingObligation.objects.filter(assignment=assignment).count() == 3
