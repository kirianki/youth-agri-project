"""Sync service tests: batch intake, idempotency, server-wins conflicts,
staff field-mode reuse, and clock-skew handling.
"""
import uuid
from datetime import date

import pytest

from apps.accounts.services import issue_credential, issue_youth_token
from apps.forms.models import FormAssignment, FormDefinition, FormVersion, Submission
from apps.sync.models import SyncBatch
from apps.sync.services import (
    DuplicateSubmission, create_submission_from_payload, process_staff_sync_batch,
    process_sync_batch,
)
from tests.factories import make_group, make_project_region, make_user, make_youth

SCHEMA = {"sections": [{"title": "Crop", "questions": [
    {"key": "crop_height_cm", "type": "number", "label": "Height", "required": True},
    {"key": "crop_condition", "type": "single_choice", "label": "Condition",
     "required": True, "choices": ["good", "fair", "poor"]},
]}]}


def _version(region):
    definition = FormDefinition.objects.create(
        slug=f"crop-{uuid.uuid4().hex[:8]}", title_en="Crop report", purpose="crop_report")
    version = FormVersion.objects.create(
        definition=definition, version_no=1, schema=SCHEMA, status="published")
    FormAssignment.objects.create(
        form_version=version, scope_type="region", region=region,
        starts_on=date(2027, 1, 1), schedule_rule={"frequency": "weekly"})
    return version


def _group_cred(region):
    group = make_group(region)
    cred = issue_credential(username=f"group-{uuid.uuid4().hex[:8]}", pin="5678",
                            owner_type="group", group=group)
    return group, cred


def _item(version, **overrides):
    body = {"id": str(uuid.uuid4()), "form_version": str(version.pk),
            "observed_on": "2027-03-01",
            "answers": {"crop_height_cm": 120, "crop_condition": "good"}}
    body.update(overrides)
    return body


@pytest.mark.django_db
def test_sync_batch_mixed_accepted_rejected():
    _, region = make_project_region()
    _, cred = _group_cred(region)
    version = _version(region)
    device_uuid = uuid.uuid4()
    items = [
        _item(version),  # accepted
        _item(version, answers={"crop_height_cm": "tall", "crop_condition": "good"}),  # rejected
        _item(version, form_version=str(uuid.uuid4())),  # rejected: unknown form
        _item(version),  # accepted
    ]
    result = process_sync_batch(credential=cred, device=device_uuid, items=items)
    assert result["item_count"] == 4
    assert result["accepted_count"] == 2
    assert result["rejected_count"] == 2
    assert all("reason" in r and r["reason"] for r in result["rejected"])
    assert result["rejected"][0]["errors"]["crop_height_cm"]
    batch = SyncBatch.objects.get(pk=result["batch_id"])
    assert batch.item_count == 4 and batch.accepted_count == 2 and batch.rejected_count == 2
    assert batch.payload_hash == result["payload_hash"]
    assert Submission.objects.count() == 2
    # Nothing is silently dropped: every item appears in exactly one list.
    seen = {a["client_id"] for a in result["accepted"]} | {r["client_id"] for r in result["rejected"]}
    assert seen == {str(i["id"]) for i in items}


@pytest.mark.django_db
def test_sync_batch_duplicate_uuid_same_hash_accepted_diff_hash_rejected():
    _, region = make_project_region()
    _, cred = _group_cred(region)
    version = _version(region)
    device_uuid = uuid.uuid4()
    item = _item(version)
    first = process_sync_batch(credential=cred, device=device_uuid, items=[item])
    assert first["accepted_count"] == 1
    # Exact resend: idempotent, returned as accepted with the same submission.
    second = process_sync_batch(credential=cred, device=device_uuid, items=[item])
    assert second["accepted_count"] == 1
    assert second["accepted"][0]["submission_id"] == first["accepted"][0]["submission_id"]
    assert Submission.objects.count() == 1
    # Same UUID, different content: rejected (server wins), never overwritten.
    changed = _item(version, id=item["id"])
    changed["answers"] = {"crop_height_cm": 150, "crop_condition": "good"}
    third = process_sync_batch(credential=cred, device=device_uuid, items=[changed])
    assert third["accepted_count"] == 0
    assert third["rejected_count"] == 1
    assert "different content" in third["rejected"][0]["reason"]
    assert Submission.objects.get(pk=item["id"]).answers.get(
        question_key="crop_height_cm").value_number == 120
    # Direct service call raises DuplicateSubmission for the same case.
    with pytest.raises(DuplicateSubmission):
        create_submission_from_payload(cred, changed)


@pytest.mark.django_db
def test_sync_batch_requires_device():
    _, region = make_project_region()
    _, cred = _group_cred(region)
    with pytest.raises(ValueError):
        process_sync_batch(credential=cred, device=None, items=[])


@pytest.mark.django_db
def test_staff_field_mode_sync_reuses_same_path():
    _, region = make_project_region()
    staff = make_user(email="staff@example.org", username="staff")
    group = make_group(region)
    version = _version(region)
    device_uuid = uuid.uuid4()
    item = _item(version, group=str(group.pk))
    result = process_staff_sync_batch(staff_user=staff, device=device_uuid, items=[item])
    assert result["accepted_count"] == 1
    submission = Submission.objects.get(pk=item["id"])
    assert submission.submitted_by_staff_id == staff.pk
    assert submission.channel == "staff_web"
    assert submission.group_id == group.pk
    # Staff batch with an unknown group is rejected, not stored.
    bad = process_staff_sync_batch(
        staff_user=staff, device=device_uuid,
        items=[_item(version, group="GRP-NOPE")])
    assert bad["rejected_count"] == 1


@pytest.mark.django_db
def test_clock_skew_device_time_stored_server_time_authoritative():
    _, region = make_project_region()
    _, cred = _group_cred(region)
    version = _version(region)
    item = _item(version, device_created_at="2020-01-01T00:00:00Z")  # wildly skewed clock
    result = process_sync_batch(credential=cred, device=uuid.uuid4(), items=[item])
    assert result["accepted_count"] == 1
    submission = Submission.objects.get(pk=item["id"])
    assert submission.device_created_at.year == 2020  # kept as evidence
    assert submission.received_at.year >= 2026  # server clock is authoritative
    assert submission.received_at > submission.device_created_at
