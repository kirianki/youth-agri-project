"""Cross-app model invariants: leases, maker-checker approvals, uniqueness."""
import pytest
from django.db import IntegrityError, transaction

from apps.config_rules.models import ApprovalRequest
from tests.factories import make_project_region, make_season_crop, make_user


@pytest.mark.django_db
def test_approval_request_maker_cannot_be_checker():
    requester = make_user(email="req@example.org", username="req")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ApprovalRequest.objects.create(
                subject_type="Settlement", subject_id="STL-1", action="approve",
                requested_by=requester, decided_by=requester,
            )


@pytest.mark.django_db
def test_approval_request_different_decider_allowed():
    requester = make_user(email="req@example.org", username="req")
    decider = make_user(email="dec@example.org", username="dec")
    approval = ApprovalRequest.objects.create(
        subject_type="Settlement", subject_id="STL-1", action="approve",
        requested_by=requester, decided_by=decider, status="approved",
    )
    assert approval.decided_by == decider
    assert approval.status == "approved"


@pytest.mark.django_db
def test_approval_request_undecided_has_no_decider():
    requester = make_user(email="req@example.org", username="req")
    approval = ApprovalRequest.objects.create(
        subject_type="Settlement", subject_id="STL-1", action="approve", requested_by=requester,
    )
    assert approval.status == "pending"
    assert approval.decided_by is None


@pytest.mark.django_db
def test_season_crop_unique_per_season_crop_region():
    project, region = make_project_region()
    make_season_crop(project, region)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            make_season_crop(project, region)


@pytest.mark.django_db
def test_region_code_unique_per_project_but_reusable_across_projects():
    project_a, region_a = make_project_region()
    project_b, _ = make_project_region(project_code="P2", region_code="R02")
    from apps.geography.models import Region
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Region.objects.create(project=project_a, name="Again", code="R01")
    other = Region.objects.create(project=project_b, name="Same code", code="R01")
    assert other.code == region_a.code
    assert other.project != region_a.project
