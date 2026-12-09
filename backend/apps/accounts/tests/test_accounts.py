import uuid

import pytest
from django.contrib.auth.hashers import check_password
from django.db import IntegrityError, transaction

from apps.accounts.models import Device, StaffUser
from apps.accounts.services import issue_credential, revoke_credential
from tests.factories import make_group, make_project_region, make_user, make_youth


@pytest.mark.django_db
def test_custom_user_model():
    u = StaffUser.objects.create_user(email="pm@example.org", username="pm", password="password1234")
    assert u.email == "pm@example.org"


@pytest.mark.django_db
def test_staff_user_username_field_is_email():
    assert StaffUser.USERNAME_FIELD == "email"
    assert StaffUser.REQUIRED_FIELDS == ["username"]
    StaffUser.objects.create_user(email="dup@example.org", username="a", password="password1234")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            StaffUser.objects.create_user(email="dup@example.org", username="b", password="password1234")


@pytest.mark.django_db
def test_issue_individual_credential():
    _, region = make_project_region()
    youth = make_youth(region)
    issuer = make_user(email="issuer@example.org", username="issuer")
    cred = issue_credential(
        username="youth-001", pin="1234", owner_type="individual", youth=youth, issued_by=issuer
    )
    assert cred.status == "active"
    assert cred.owner_type == "individual"
    assert cred.youth == youth
    assert cred.group is None
    assert cred.issued_by == issuer
    assert cred.pin_hash != "1234"
    assert check_password("1234", cred.pin_hash)
    assert not check_password("9999", cred.pin_hash)


@pytest.mark.django_db
def test_issue_group_credential():
    _, region = make_project_region()
    group = make_group(region)
    cred = issue_credential(username="group-001", pin="5678", owner_type="group", group=group)
    assert cred.status == "active"
    assert cred.group == group
    assert cred.youth is None


@pytest.mark.django_db
def test_revoke_credential_sets_status_revoked_at_and_by():
    _, region = make_project_region()
    youth = make_youth(region)
    issuer = make_user(email="issuer@example.org", username="issuer")
    revoker = make_user(email="revoker@example.org", username="revoker")
    cred = issue_credential(username="youth-001", pin="1234", owner_type="individual", youth=youth, issued_by=issuer)
    revoke_credential(cred, by=revoker)
    cred.refresh_from_db()
    assert cred.status == "revoked"
    assert cred.revoked_at is not None
    assert cred.revoked_by == revoker


@pytest.mark.django_db
def test_credential_both_owners_rejected():
    _, region = make_project_region()
    youth = make_youth(region)
    group = make_group(region)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            issue_credential(username="both-001", pin="1234", owner_type="individual", youth=youth, group=group)


@pytest.mark.django_db
def test_credential_neither_owner_rejected():
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            issue_credential(username="none-001", pin="1234", owner_type="individual")


@pytest.mark.django_db
def test_credential_owner_type_must_match_owner():
    _, region = make_project_region()
    youth = make_youth(region)
    group = make_group(region)
    # Individual type but a group owner.
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            issue_credential(username="mm-001", pin="1234", owner_type="individual", group=group)
    # Group type but an individual owner.
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            issue_credential(username="mm-002", pin="1234", owner_type="group", youth=youth)


@pytest.mark.django_db
def test_credential_username_unique():
    _, region = make_project_region()
    youth = make_youth(region)
    issue_credential(username="dup-001", pin="1234", owner_type="individual", youth=youth)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            issue_credential(username="dup-001", pin="4321", owner_type="individual", youth=youth)


@pytest.mark.django_db
def test_device_exactly_one_owner():
    _, region = make_project_region()
    youth = make_youth(region)
    staff = make_user()
    cred = issue_credential(username="dev-001", pin="1234", owner_type="individual", youth=youth)
    assert Device.objects.create(credential=cred, device_uuid=uuid.uuid4()).credential == cred
    assert Device.objects.create(staff=staff, device_uuid=uuid.uuid4()).staff == staff
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Device.objects.create(credential=cred, staff=staff, device_uuid=uuid.uuid4())
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Device.objects.create(device_uuid=uuid.uuid4())


@pytest.mark.django_db
def test_device_uuid_unique():
    _, region = make_project_region()
    youth = make_youth(region)
    cred = issue_credential(username="dev-001", pin="1234", owner_type="individual", youth=youth)
    device_uuid = uuid.uuid4()
    Device.objects.create(credential=cred, device_uuid=device_uuid)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Device.objects.create(credential=cred, device_uuid=device_uuid)
