"""Form submissions, obligations and the next-due sweep.

Submission status transitions use core.services.transition with an explicit
allowed map, exactly as the design intends. transition() only includes
`version` in update_fields for models that have that field (Submission is a
plain Model without one).
"""
from datetime import date, timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.services import InvalidTransition, transition
from apps.forms.models import (
    FormVersion, ReportingObligation, Submission, SubmissionAnswer, SubmissionMedia,
)
from apps.forms.services import generate_obligations_for_assignment, sweep_obligation_statuses
from tests.factories import make_form_assignment, make_group, make_project_region, make_youth

SUBMISSION_MAP = {
    "draft": {"queued", "received"},
    "queued": {"received"},
    "received": {"received_media_pending", "accepted", "queried"},
    "received_media_pending": {"accepted"},
    "accepted": set(),
    "queried": {"accepted"},
    "superseded": set(),
}

def _submission(region, status="draft"):
    _, version, _ = make_form_assignment(region)
    return Submission.objects.create(
        form_version=version, region=region, channel="app", status=status,
        observed_on=date(2027, 1, 1),
    )


def _obligation(region, assignment, due_date, grace_until, status="upcoming", group=None):
    return ReportingObligation.objects.create(
        assignment=assignment, region=region, group=group,
        due_date=due_date, grace_until=grace_until, status=status,
    )


@pytest.mark.django_db
def test_generate_obligations_idempotent_on_rerun():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    group = make_group(region)
    today = timezone.now().date()
    owners = [{"group": group, "region": region, "due_date": today, "grace_days": 3}]
    assert generate_obligations_for_assignment(assignment, owners) == 1
    assert generate_obligations_for_assignment(assignment, owners) == 0
    assert ReportingObligation.objects.filter(assignment=assignment).count() == 1


@pytest.mark.django_db
def test_generate_obligations_sets_grace_until_and_new_due_date_creates_more():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    group = make_group(region)
    due = date(2027, 3, 1)
    owners = [{"group": group, "region": region, "due_date": due, "grace_days": 5}]
    assert generate_obligations_for_assignment(assignment, owners) == 1
    obligation = ReportingObligation.objects.get(assignment=assignment)
    assert obligation.grace_until == date(2027, 3, 6)
    assert obligation.status == "upcoming"
    # A different due date for the same owner is a distinct obligation.
    owners2 = [{"group": group, "region": region, "due_date": date(2027, 3, 8), "grace_days": 3}]
    assert generate_obligations_for_assignment(assignment, owners2) == 1
    assert ReportingObligation.objects.filter(assignment=assignment).count() == 2


@pytest.mark.django_db
def test_generate_obligations_default_grace_is_three_days():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    group = make_group(region)
    due = date(2027, 3, 1)
    generate_obligations_for_assignment(assignment, [{"group": group, "region": region, "due_date": due}])
    assert ReportingObligation.objects.get(assignment=assignment).grace_until == date(2027, 3, 4)


@pytest.mark.django_db
def test_sweep_upcoming_to_due():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    today = timezone.now().date()
    _obligation(region, assignment, due_date=today - timedelta(days=1),
                grace_until=today + timedelta(days=2), status="upcoming")
    result = sweep_obligation_statuses()
    assert result["due"] == 1
    assert ReportingObligation.objects.get(assignment=assignment).status == "due"


@pytest.mark.django_db
def test_sweep_due_to_overdue_when_grace_passed():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    today = timezone.now().date()
    _obligation(region, assignment, due_date=today - timedelta(days=5),
                grace_until=today - timedelta(days=1), status="due")
    result = sweep_obligation_statuses()
    assert result["overdue"] == 1
    assert ReportingObligation.objects.get(assignment=assignment).status == "overdue"


@pytest.mark.django_db
def test_sweep_leaves_future_obligations_and_in_grace_due_alone():
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    today = timezone.now().date()
    future = _obligation(region, assignment, due_date=today + timedelta(days=3),
                         grace_until=today + timedelta(days=6), status="upcoming")
    in_grace = _obligation(region, assignment, due_date=today - timedelta(days=1),
                           grace_until=today + timedelta(days=2), status="due")
    result = sweep_obligation_statuses()
    assert result == {"due": 0, "overdue": 0}
    assert ReportingObligation.objects.get(pk=future.pk).status == "upcoming"
    assert ReportingObligation.objects.get(pk=in_grace.pk).status == "due"


@pytest.mark.django_db
def test_sweep_upcoming_past_grace_goes_straight_to_overdue():
    # The sweep first flips upcoming->due, then due->overdue in the same run,
    # so an obligation past both dates ends overdue and is counted in both.
    _, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    today = timezone.now().date()
    obligation = _obligation(region, assignment, due_date=today - timedelta(days=5),
                             grace_until=today - timedelta(days=1), status="upcoming")
    result = sweep_obligation_statuses()
    assert result == {"due": 1, "overdue": 1}
    assert ReportingObligation.objects.get(pk=obligation.pk).status == "overdue"


@pytest.mark.django_db
def test_submission_invalid_transition_raises_and_keeps_status():
    _, region = make_project_region()
    submission = _submission(region, status="draft")
    with pytest.raises(InvalidTransition):
        transition(submission, "accepted", SUBMISSION_MAP)  # draft -> accepted is not allowed
    submission.refresh_from_db()
    assert submission.status == "draft"


@pytest.mark.django_db
def test_submission_valid_transition_chain():
    _, region = make_project_region()
    submission = _submission(region, status="draft")
    transition(submission, "queued", SUBMISSION_MAP)
    transition(submission, "received", SUBMISSION_MAP)
    transition(submission, "accepted", SUBMISSION_MAP)
    submission.refresh_from_db()
    assert submission.status == "accepted"


@pytest.mark.django_db
def test_submission_media_pending_to_complete():
    # SubmissionMedia carries its state in `upload_status`, not `status`, so
    # the generic transition() helper (which reads/writes .status) does not
    # apply to it; the upload lifecycle itself is pending -> uploading -> complete.
    _, region = make_project_region()
    submission = _submission(region, status="received")
    media = SubmissionMedia.objects.create(
        submission=submission, question_key="crop_photo", upload_status="pending",
        file="uploads/photo.jpg", sha256="a" * 64,
    )
    assert media.upload_status == "pending"
    media.upload_status = "uploading"
    media.save()
    media.refresh_from_db()
    assert media.upload_status == "uploading"
    media.upload_status = "complete"
    media.save()
    media.refresh_from_db()
    assert media.upload_status == "complete"
    assert media.submission == submission


@pytest.mark.django_db
def test_submission_media_failed_upload_is_recorded():
    _, region = make_project_region()
    submission = _submission(region, status="received")
    media = SubmissionMedia.objects.create(
        submission=submission, question_key="crop_photo", upload_status="pending",
    )
    media.upload_status = "failed"
    media.save()
    media.refresh_from_db()
    assert media.upload_status == "failed"


@pytest.mark.django_db
def test_submission_answer_uniqueness():
    _, region = make_project_region()
    submission = _submission(region, status="received")
    SubmissionAnswer.objects.create(submission=submission, question_key="crop_height", value_number=120)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            SubmissionAnswer.objects.create(
                submission=submission, question_key="crop_height", value_number=130)
    # Same question at a different repeat index is a distinct answer.
    SubmissionAnswer.objects.create(
        submission=submission, question_key="crop_height", repeat_index=1, value_number=125)
    assert submission.answers.filter(question_key="crop_height").count() == 2


@pytest.mark.django_db
def test_form_version_unique_per_definition():
    _, region = make_project_region()
    definition, version, _ = make_form_assignment(region)
    assert version.version_no == 1
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            FormVersion.objects.create(definition=definition, version_no=1, schema={})
    FormVersion.objects.create(definition=definition, version_no=2, schema={})
    assert definition.versions.count() == 2
