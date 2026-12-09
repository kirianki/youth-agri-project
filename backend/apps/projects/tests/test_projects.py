"""PM dashboard and project-model invariants."""
from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.projects.models import CalendarEvent, Risk, Task, WorkplanItem
from apps.projects.services import pm_dashboard
from apps.forms.models import ReportingObligation
from tests.factories import (
    make_form_assignment, make_group, make_project_region, make_user,
)


@pytest.mark.django_db
def test_pm_dashboard_counts_next_due_overdue_blocked_risks_tasks_and_events():
    user = make_user()
    project, region = make_project_region()
    _, _, assignment = make_form_assignment(region)
    group = make_group(region)
    today = timezone.now().date()
    ReportingObligation.objects.create(
        assignment=assignment, region=region, group=group,
        due_date=today - timedelta(days=1), grace_until=today + timedelta(days=2), status="due")
    ReportingObligation.objects.create(
        assignment=assignment, region=region, group=group,
        due_date=today - timedelta(days=5), grace_until=today - timedelta(days=1), status="overdue")
    Task.objects.create(title="Due task", assignee=user, region=region,
                        due_date=today, status="todo")
    Task.objects.create(title="Blocked task", assignee=user, region=region,
                        due_date=today + timedelta(days=30), status="blocked")
    Task.objects.create(title="Done task", assignee=user, region=region,
                        due_date=today, status="done")
    Risk.objects.create(title="Open risk", owner=user, region=region,
                        likelihood=3, impact=4, status="open")
    Risk.objects.create(title="Closed risk", owner=user, region=region,
                        likelihood=2, impact=2, status="closed")
    CalendarEvent.objects.create(
        title="Training day", event_type="training", region=region, owner=user,
        starts_at=timezone.now() + timedelta(days=1), ends_at=timezone.now() + timedelta(days=1, hours=2))
    CalendarEvent.objects.create(
        title="Past visit", event_type="visit", region=region, owner=user,
        starts_at=timezone.now() - timedelta(days=2), ends_at=timezone.now() - timedelta(days=2, hours=-1))

    dashboard = pm_dashboard(user=user)
    assert set(dashboard) == {
        "next_report_due", "overdue_obligations", "tasks_due_this_week",
        "blocked_tasks", "open_risks", "upcoming_events",
    }
    assert len(dashboard["next_report_due"]) == 2
    assert dashboard["overdue_obligations"] == 1
    assert dashboard["tasks_due_this_week"] == 1  # only the open task due by today
    assert dashboard["blocked_tasks"] == 1
    assert dashboard["open_risks"] == 1
    assert [event["title"] for event in dashboard["upcoming_events"]] == ["Training day"]


@pytest.mark.django_db
def test_risk_score_is_likelihood_times_impact():
    user = make_user()
    _, region = make_project_region()
    risk = Risk.objects.create(title="Drought", owner=user, region=region, likelihood=3, impact=4)
    assert risk.score == 12
    assert Risk.objects.create(title="Minor", owner=user, region=region, likelihood=1, impact=1).score == 1
    assert Risk.objects.create(title="Severe", owner=user, region=region, likelihood=5, impact=5).score == 25


@pytest.mark.django_db
def test_risk_likelihood_and_impact_bounded_one_to_five():
    user = make_user()
    _, region = make_project_region()
    for likelihood, impact in [(0, 3), (6, 3), (3, 0), (3, 6)]:
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                Risk.objects.create(title="Bad", owner=user, region=region,
                                    likelihood=likelihood, impact=impact)


@pytest.mark.django_db
def test_workplan_item_percent_complete_bounded_zero_to_100():
    user = make_user()
    _, region = make_project_region()
    item = WorkplanItem.objects.create(
        title="Training", owner=user, region=region,
        planned_start="2027-01-01", planned_end="2027-03-31", percent_complete=100)
    assert item.percent_complete == 100
    for bad_percent in (101, -1):
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                WorkplanItem.objects.create(
                    title="Bad", owner=user, region=region,
                    planned_start="2027-01-01", planned_end="2027-03-31",
                    percent_complete=bad_percent)
