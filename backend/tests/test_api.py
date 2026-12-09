"""API smoke: schema, admin login, auth gating, /me, scoped youths, calendar."""
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.models import StaffRegionScope
from apps.projects.models import CalendarEvent
from tests.factories import make_project_region, make_user, make_youth


def _results(response):
    data = response.json()
    if isinstance(data, dict):
        return data.get("results", []), data.get("count")
    return data, len(data)


@pytest.mark.django_db
def test_api_schema_unauthenticated():
    assert Client().get("/api/schema/").status_code == 200


@pytest.mark.django_db
def test_admin_login_page_loads():
    assert Client().get("/admin/login/").status_code == 200


@pytest.mark.django_db
def test_me_requires_auth():
    assert Client().get("/api/v1/auth/me/").status_code in (401, 403)


@pytest.mark.django_db
def test_me_returns_logged_in_staff_user():
    user = make_user(email="pm@example.org", username="pm")
    client = Client()
    client.force_login(user)
    response = client.get("/api/v1/auth/me/")
    assert response.status_code == 200
    assert response.json()["email"] == "pm@example.org"


@pytest.mark.django_db
def test_pm_dashboard_requires_auth():
    assert Client().get("/api/v1/staff/dashboard/pm/").status_code in (401, 403)


@pytest.mark.django_db
def test_pm_dashboard_authenticated_returns_dashboard_keys():
    user = make_user(email="pm@example.org", username="pm")
    client = Client()
    client.force_login(user)
    response = client.get("/api/v1/staff/dashboard/pm/")
    assert response.status_code == 200
    assert set(response.json()) == {
        "next_report_due", "overdue_obligations", "tasks_due_this_week",
        "blocked_tasks", "open_risks", "upcoming_events",
    }


@pytest.mark.django_db
def test_calendar_requires_auth():
    assert Client().get("/api/v1/staff/calendar/").status_code in (401, 403)


@pytest.mark.django_db
def test_calendar_list_returns_events_for_superuser():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    _, region = make_project_region()
    CalendarEvent.objects.create(
        title="Training day", event_type="training", region=region, owner=admin,
        starts_at=timezone.now() + timedelta(days=1),
        ends_at=timezone.now() + timedelta(days=1, hours=2))
    client = Client()
    client.force_login(admin)
    response = client.get("/api/v1/staff/calendar/")
    assert response.status_code == 200
    results, _ = _results(response)
    assert [event["title"] for event in results] == ["Training day"]


@pytest.mark.django_db
def test_youths_list_scoped_to_assigned_region():
    _, region_a = make_project_region()
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    youth_a = make_youth(region_a, phone="+254700000001")
    make_youth(region_b, phone="+254700000002")
    staff = make_user(email="field@example.org", username="field")
    StaffRegionScope.objects.create(staff=staff, region=region_a, scope_level="operate")
    client = Client()
    client.force_login(staff)
    response = client.get("/api/v1/staff/youths/")
    assert response.status_code == 200
    results, count = _results(response)
    assert count == 1
    assert [y["code"] for y in results] == [youth_a.code]


@pytest.mark.django_db
def test_youths_list_no_scope_returns_empty():
    _, region_a = make_project_region()
    make_youth(region_a)
    staff = make_user(email="noscope@example.org", username="noscope")
    client = Client()
    client.force_login(staff)
    response = client.get("/api/v1/staff/youths/")
    assert response.status_code == 200
    _results_list, count = _results(response)
    assert count == 0


@pytest.mark.django_db
def test_youths_list_superuser_sees_all_regions():
    _, region_a = make_project_region()
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    make_youth(region_a, phone="+254700000001")
    make_youth(region_b, phone="+254700000002")
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    client = Client()
    client.force_login(admin)
    response = client.get("/api/v1/staff/youths/")
    assert response.status_code == 200
    _results_list, count = _results(response)
    assert count == 2


@pytest.mark.django_db
def test_youths_list_requires_auth():
    assert Client().get("/api/v1/staff/youths/").status_code in (401, 403)
