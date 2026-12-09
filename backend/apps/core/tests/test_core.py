import pytest
from django.test import Client

from apps.accounts.models import StaffRegionScope
from apps.core.services import InvalidTransition, next_code, scope_filter, transition
from apps.people.models import Youth
from tests.factories import make_project_region, make_user, make_youth


@pytest.mark.django_db
def test_project_boots():
    assert Client().get("/api/schema/").status_code in (200, 401, 403)


@pytest.mark.django_db
def test_next_code_increments_per_prefix():
    assert next_code("YTH") == "YTH-000001"
    assert next_code("YTH") == "YTH-000002"
    # A different prefix has its own sequence.
    assert next_code("STL") == "STL-000001"
    assert next_code("YTH") == "YTH-000003"


@pytest.mark.django_db
def test_next_code_custom_width():
    assert next_code("GRP-R01", width=3) == "GRP-R01-001"
    assert next_code("GRP-R01", width=3) == "GRP-R01-002"


YOUTH_MAP = {
    "registered": {"screened", "exited"},
    "screened": {"eligible", "ineligible"},
    "eligible": {"grouped"},
    "grouped": {"allocated"},
}


@pytest.mark.django_db
def test_transition_valid_move_updates_status_and_version():
    _, region = make_project_region()
    youth = make_youth(region)
    assert youth.version == 1
    transition(youth, "screened", YOUTH_MAP)
    youth.refresh_from_db()
    assert youth.status == "screened"
    assert youth.version == 2


@pytest.mark.django_db
def test_transition_invalid_move_raises_and_leaves_status():
    _, region = make_project_region()
    youth = make_youth(region)
    with pytest.raises(InvalidTransition):
        transition(youth, "eligible", YOUTH_MAP)  # registered -> eligible is not allowed
    youth.refresh_from_db()
    assert youth.status == "registered"


@pytest.mark.django_db
def test_scope_filter_superuser_sees_all_regions():
    _, region_a = make_project_region()
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    make_youth(region_a, phone="+254700000001")
    make_youth(region_b, phone="+254700000002")
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    assert scope_filter(Youth.objects.all(), admin).count() == 2


@pytest.mark.django_db
def test_scope_filter_staff_sees_only_assigned_region():
    _, region_a = make_project_region()
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    youth_a = make_youth(region_a, phone="+254700000001")
    make_youth(region_b, phone="+254700000002")
    staff = make_user(email="field@example.org", username="field")
    StaffRegionScope.objects.create(staff=staff, region=region_a, scope_level="view")
    visible = scope_filter(Youth.objects.all(), staff)
    assert list(visible) == [youth_a]


@pytest.mark.django_db
def test_scope_filter_staff_with_no_regions_sees_nothing_fail_closed():
    _, region_a = make_project_region()
    make_youth(region_a)
    staff = make_user(email="noscope@example.org", username="noscope")
    assert scope_filter(Youth.objects.all(), staff).count() == 0
    # A view-level scope still grants visibility of that region (the level
    # governs what the staff member may do, not whether rows are visible).
    staff2 = make_user(email="viewer@example.org", username="viewer")
    StaffRegionScope.objects.create(staff=staff2, region=region_a, scope_level="view")
    assert scope_filter(Youth.objects.all(), staff2).count() == 1
