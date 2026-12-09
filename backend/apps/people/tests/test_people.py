import pytest
from django.db import IntegrityError, transaction

from apps.people.models import EligibilityCheck, GroupMembership, Youth
from apps.people.services import create_group, register_youth
from tests.factories import make_group, make_project_region, make_user, make_youth, make_youths


@pytest.mark.django_db
def test_register_youth_assigns_code_and_fields():
    _, region = make_project_region()
    youth = register_youth(region=region, first_name="Amina", last_name="Kamau", phone_e164="+254700000001")
    assert youth.code.startswith("YTH-")
    assert youth.region == region
    assert youth.status == "registered"
    second = register_youth(region=region, first_name="Brian", last_name="Otieno", phone_e164="+254700000002")
    assert second.code != youth.code
    assert Youth.objects.filter(region=region).count() == 2


@pytest.mark.django_db
def test_register_youth_national_id_hash_and_last4_auto_set():
    _, region = make_project_region()
    youth = register_youth(
        region=region, first_name="Amina", last_name="Kamau",
        phone_e164="+254700000001", national_id="12345678",
    )
    assert youth.national_id == "12345678"
    assert youth.national_id_last4 == "5678"
    assert youth.national_id_hash is not None
    assert len(youth.national_id_hash) == 64
    # Same national ID hashes the same way; a different one differs.
    other = register_youth(
        region=region, first_name="Brian", last_name="Otieno",
        phone_e164="+254700000002", national_id="87654321",
    )
    assert other.national_id_hash != youth.national_id_hash
    assert other.national_id_last4 == "4321"


@pytest.mark.django_db
def test_create_group_defaults_target_size_ten():
    _, region = make_project_region()
    group = create_group(region=region, name="Group 1")
    assert group.code.startswith("GRP-R01-")
    assert group.target_size == 10
    assert group.status == "forming"
    custom = create_group(region=region, name="Group 2", target_size=12)
    assert custom.target_size == 12
    assert custom.code != group.code


@pytest.mark.django_db
def test_group_membership_add_and_active_flag():
    _, region = make_project_region()
    group = make_group(region)
    youth = make_youth(region)
    membership = GroupMembership.objects.create(group=group, youth=youth, role="member")
    assert membership.is_active
    assert group.memberships.filter(youth=youth, left_on__isnull=True).count() == 1


@pytest.mark.django_db
def test_group_membership_duplicate_active_rejected():
    _, region = make_project_region()
    group = make_group(region)
    youth = make_youth(region)
    GroupMembership.objects.create(group=group, youth=youth, role="member")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            GroupMembership.objects.create(group=group, youth=youth, role="member")


@pytest.mark.django_db
def test_group_membership_one_active_officer_per_role():
    _, region = make_project_region()
    group = make_group(region)
    chair, secretary = make_youths(region, 2)
    GroupMembership.objects.create(group=group, youth=chair, role="chair")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            GroupMembership.objects.create(group=group, youth=secretary, role="chair")
    # A different officer role for the second youth is fine.
    GroupMembership.objects.create(group=group, youth=secretary, role="secretary")
    assert group.memberships.filter(left_on__isnull=True).count() == 2


@pytest.mark.django_db
def test_group_membership_can_rejoin_after_leaving():
    from django.utils import timezone

    _, region = make_project_region()
    group = make_group(region)
    youth = make_youth(region)
    first = GroupMembership.objects.create(group=group, youth=youth, role="chair")
    first.left_on = timezone.now().date()
    first.save()
    assert not first.is_active
    second = GroupMembership.objects.create(group=group, youth=youth, role="chair")
    assert second.is_active
    assert group.memberships.filter(youth=youth, left_on__isnull=True).count() == 1


@pytest.mark.django_db
def test_eligibility_pass_needs_no_approver():
    _, region = make_project_region()
    youth = make_youth(region)
    checker = make_user(email="checker@example.org", username="checker")
    check = EligibilityCheck.objects.create(
        youth=youth, criterion_key="age", result="pass", checked_by=checker
    )
    assert check.result == "pass"
    assert check.waiver_approved_by is None


@pytest.mark.django_db
def test_eligibility_waived_without_approver_rejected():
    _, region = make_project_region()
    youth = make_youth(region)
    checker = make_user(email="checker@example.org", username="checker")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            EligibilityCheck.objects.create(
                youth=youth, criterion_key="land", result="waived", checked_by=checker
            )


@pytest.mark.django_db
def test_eligibility_waived_with_approver_ok():
    _, region = make_project_region()
    youth = make_youth(region)
    checker = make_user(email="checker@example.org", username="checker")
    approver = make_user(email="approver@example.org", username="approver")
    check = EligibilityCheck.objects.create(
        youth=youth, criterion_key="land", result="waived",
        checked_by=checker, waiver_approved_by=approver,
    )
    assert check.waiver_approved_by == approver
