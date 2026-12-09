"""Guarded transitions: allowed maps, invalid-transition 409s,
maker-checker 403s, and service-level transition behaviour."""
import json
from datetime import date
from decimal import Decimal

import pytest
from django.test import Client

from apps.accounts.models import StaffRegionScope
from apps.config_rules.models import ConfigSetting, ConfigVersion
from apps.harvest.models import HarvestLot
from apps.inputs.models import PurchaseRequest
from apps.people.models import GroupMembership
from tests.factories import (make_group, make_lot, make_project_region, make_season_crop,
                             make_user, make_youth)

BASE = "/api/v1/staff"


def _client(user):
    c = Client()
    c.force_login(user)
    return c


def _post(client, url, data=None):
    return client.post(url, data=json.dumps(data or {}), content_type="application/json")


def _transition(client, url, to_status, user=None):
    return _post(client, f"{url}transition/", {"to_status": to_status})


@pytest.mark.django_db
def test_youth_transition_valid_and_invalid():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    _, region = make_project_region()
    youth = make_youth(region)
    client = _client(admin)
    resp = _transition(client, f"{BASE}/youths/{youth.id}/", "eligible")
    assert resp.status_code == 409  # registered -> eligible is not allowed
    assert resp.json()["error"]["code"] == "invalid_transition"
    resp = _transition(client, f"{BASE}/youths/{youth.id}/", "screened")
    assert resp.status_code == 200
    assert resp.json()["status"] == "screened"
    resp = _transition(client, f"{BASE}/youths/{youth.id}/", "eligible")
    assert resp.status_code == 200
    youth.refresh_from_db()
    assert youth.version == 3  # create (1) + two transitions


@pytest.mark.django_db
def test_purchase_request_maker_checker_on_approve():
    _, region = make_project_region()
    maker = make_user(email="maker@example.org", username="maker")
    approver = make_user(email="approver@example.org", username="approver")
    StaffRegionScope.objects.create(staff=maker, region=region, scope_level="operate")
    StaffRegionScope.objects.create(staff=approver, region=region, scope_level="operate")
    pr = PurchaseRequest.objects.create(
        code="PR-1", region=region, requested_by=maker, needed_by=date(2027, 2, 1),
        status="pending_approval", created_by=maker)
    # The requester cannot approve their own request.
    resp = _transition(_client(maker), f"{BASE}/purchase-requests/{pr.id}/", "approved")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "maker_checker"
    resp = _transition(_client(approver), f"{BASE}/purchase-requests/{pr.id}/", "approved")
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"
    pr.refresh_from_db()
    assert pr.status == "approved"
    # approved -> draft is not a valid move.
    resp = _transition(_client(approver), f"{BASE}/purchase-requests/{pr.id}/", "draft")
    assert resp.status_code == 409


@pytest.mark.django_db
def test_harvest_lot_transition_map():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    lot = make_lot(admin, region, season_crop, group=group, code="HVT-3", net_weight=None)
    client = _client(admin)
    resp = _transition(client, f"{BASE}/harvest-lots/{lot.id}/", "settled")
    assert resp.status_code == 409
    resp = _transition(client, f"{BASE}/harvest-lots/{lot.id}/", "graded")
    assert resp.status_code == 200
    assert resp.json()["status"] == "graded"


@pytest.mark.django_db
def test_settlement_approve_maker_checker_via_transition():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    youth = make_youth(region, phone="+254700000301")
    GroupMembership.objects.create(group=group, youth=youth)
    lot = make_lot(admin, region, season_crop, group=group, code="HVT-4")
    client = _client(admin)
    resp = _post(client, f"{BASE}/settlements/compute/",
                 {"lot_id": str(lot.id), "price_per_kg": "50", "deductions": []})
    assert resp.status_code == 201, resp.content[:300]
    settlement_id = resp.json()["id"]
    # The user who computed it (admin, created_by) cannot approve it.
    resp = _transition(client, f"{BASE}/settlements/{settlement_id}/", "approved")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "maker_checker"
    other = make_user(email="other@example.org", username="other")
    StaffRegionScope.objects.create(staff=other, region=region, scope_level="operate")
    resp = _transition(_client(other), f"{BASE}/settlements/{settlement_id}/", "approved")
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"


@pytest.mark.django_db
def test_config_version_transition_and_approve_supersedes():
    _, region = make_project_region()
    maker = make_user(email="vmaker@example.org", username="vmaker")
    approver = make_user(email="vapprover@example.org", username="vapprover")
    setting = ConfigSetting.objects.create(key="harvest.price_per_kg", value_type="decimal")
    old = ConfigVersion.objects.create(setting=setting, scope_type="project", value=40,
                                       effective_from=date(2026, 1, 1), status="approved",
                                       created_by=approver)
    new = ConfigVersion.objects.create(setting=setting, scope_type="project", value=55,
                                       effective_from=date(2026, 6, 1), status="draft",
                                       created_by=maker)
    resp = _post(_client(approver), f"{BASE}/config-versions/{new.id}/approve/")
    assert resp.status_code == 200
    old.refresh_from_db()
    assert old.status == "superseded"
    new.refresh_from_db()
    assert new.status == "approved"
    assert new.approved_by == approver


@pytest.mark.django_db
def test_training_event_complete_marks_youth_trained():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    _, region = make_project_region()
    youth = make_youth(region)
    from apps.training.models import Attendance, TrainingEvent
    event = TrainingEvent.objects.create(
        training_type="youth", region=region, title="Youth training",
        starts_on=date(2027, 1, 1), ends_on=date(2027, 1, 3), status="ongoing")
    Attendance.objects.create(event=event, youth=youth, present=True, recorded_by=admin)
    resp = _post(_client(admin), f"{BASE}/training-events/{event.id}/complete/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["trained_count"] == 1
    assert resp.json()["attendance_pct"] == "100"
    youth.refresh_from_db()
    assert youth.status == "trained"
    event.refresh_from_db()
    assert event.status == "completed"


@pytest.mark.django_db
def test_task_and_budget_transition_maps():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    _, region = make_project_region()
    from apps.accounting.models import Budget
    from apps.projects.models import Task
    client = _client(admin)
    task = Task.objects.create(title="Visit group", assignee=admin, region=region, status="todo")
    resp = _transition(client, f"{BASE}/tasks/{task.id}/", "done")
    assert resp.status_code == 409  # todo -> done is not allowed
    resp = _transition(client, f"{BASE}/tasks/{task.id}/", "in_progress")
    assert resp.status_code == 200
    budget = Budget.objects.create(name="2027 budget", status="draft")
    resp = _transition(client, f"{BASE}/budgets/{budget.id}/", "closed")
    assert resp.status_code == 409  # draft -> closed is not allowed
    resp = _transition(client, f"{BASE}/budgets/{budget.id}/", "approved")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_transition_without_map_returns_400():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    _, region = make_project_region()
    from apps.geography.models import Site
    site = Site.objects.create(region=region, name="Store site")
    resp = _transition(_client(admin), f"{BASE}/sites/{site.id}/", "closed")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_scoped_staff_cannot_transition_cross_region_object():
    _, region_a = make_project_region()
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    youth_b = make_youth(region_b, phone="+254700000302")
    staff = make_user(email="field@example.org", username="field")
    StaffRegionScope.objects.create(staff=staff, region=region_a, scope_level="operate")
    resp = _transition(_client(staff), f"{BASE}/youths/{youth_b.id}/", "screened")
    assert resp.status_code == 404
