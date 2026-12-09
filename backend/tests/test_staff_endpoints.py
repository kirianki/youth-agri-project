"""Staff endpoints: every new/registered resource, scope, versioning,
actions (submissions, distributions, grading, sales, settlements,
payments, journals, config, obligations), audit read-only, sync-health,
calendar ICS, region dashboard."""
import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.models import StaffRegionScope
from apps.audit.services import log_audit
from apps.config_rules.models import ApprovalRequest, ConfigSetting, ConfigVersion
from apps.forms.models import FormAssignment, ReportingObligation, Submission
from apps.geography.models import Site
from apps.harvest.models import Aggregation, AggregationLot, GradingResult, HarvestLot, PaymentInstruction
from apps.inputs.models import (InputDistribution, InputDistributionLine, StockBalance,
                                Store)
from apps.inputs.services import move_stock
from apps.people.models import GroupMembership
from apps.projects.models import CalendarEvent
from apps.training.models import Attendance, TrainingEvent
from tests.factories import (make_group, make_lot, make_project_region, make_season_crop,
                             make_site_store, make_user, make_youth, make_form_assignment,
                             make_parcel_plot, make_allocation)

BASE = "/api/v1/staff"


def _client(user):
    c = Client()
    c.force_login(user)
    return c


def _json(client, method, url, data=None):
    fn = getattr(client, method)
    if data is None:
        return fn(url)
    return fn(url, data=json.dumps(data), content_type="application/json")


def _setup():
    admin = make_user(email="admin@example.org", username="admin", superuser=True)
    project, region = make_project_region()
    return admin, project, region


def _scoped_staff(region, email="field@example.org", username="field"):
    staff = make_user(email=email, username=username)
    StaffRegionScope.objects.create(staff=staff, region=region, scope_level="operate")
    return staff


@pytest.mark.django_db
def test_new_resources_list_ok():
    admin, project, region = _setup()
    client = _client(admin)
    urls = [
        "projects", "regions", "sites", "seasons", "crops", "season-crops",
        "growth-stages", "crop-calendar-entries", "stores", "purchase-requests",
        "goods-receipts", "aggregations", "sales", "payment-batches",
        "workplan-items", "meetings", "consultations", "attendance",
        "assessments", "interventions", "eligibility-checks", "consents",
        "group-memberships", "funds", "accounting-periods", "budget-lines",
        "bank-accounts", "statement-lines", "form-versions", "form-assignments",
        "submission-answers", "submission-media", "approvals", "audit-logs",
        "documents", "staff-users",
    ]
    for prefix in urls:
        response = client.get(f"{BASE}/{prefix}/")
        assert response.status_code == 200, (prefix, response.status_code, response.content[:200])


@pytest.mark.django_db
def test_scope_denial_no_scope_sees_nothing():
    admin, project, region = _setup()
    make_youth(region)
    staff = make_user(email="noscope@example.org", username="noscope")
    response = _client(staff).get(f"{BASE}/youths/")
    assert response.status_code == 200
    assert response.json()["count"] == 0


@pytest.mark.django_db
def test_cross_region_read_is_404():
    admin, project, region_a = _setup()
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    youth_b = make_youth(region_b, phone="+254700000002")
    staff = _scoped_staff(region_a)
    response = _client(staff).get(f"{BASE}/youths/{youth_b.id}/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_staff_users_restricted_to_superuser_or_manage_users():
    admin, project, region = _setup()
    staff = _scoped_staff(region)
    assert _client(staff).get(f"{BASE}/staff-users/").status_code == 403
    assert _client(staff).post(f"{BASE}/staff-users/", data=json.dumps(
        {"email": "x@example.org", "username": "x"}), content_type="application/json").status_code == 403
    assert _client(admin).get(f"{BASE}/staff-users/").status_code == 200


@pytest.mark.django_db
def test_patch_requires_version_and_rejects_stale():
    admin, project, region = _setup()
    youth = make_youth(region)
    client = _client(admin)
    url = f"{BASE}/youths/{youth.id}/"
    assert _json(client, "patch", url, {"first_name": "Nope"}).status_code == 409
    resp = _json(client, "patch", url, {"first_name": "Nope", "version": youth.version + 5})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "version_conflict"
    assert str(youth.version) in resp.json()["error"]["message"]
    resp = _json(client, "patch", url, {"first_name": "Amina2", "version": youth.version})
    assert resp.status_code == 200
    assert resp.json()["first_name"] == "Amina2"


@pytest.mark.django_db
def test_soft_delete_sets_is_deleted_and_hard_delete_405():
    admin, project, region = _setup()
    youth = make_youth(region)
    client = _client(admin)
    assert client.delete(f"{BASE}/youths/{youth.id}/").status_code == 204
    youth.refresh_from_db()
    assert youth.is_deleted is True
    assert client.get(f"{BASE}/youths/{youth.id}/").status_code == 404
    # Submission has no is_deleted: DELETE is 405.
    definition, version, assignment = make_form_assignment(region)
    sub = Submission.objects.create(form_version=version, region=region, status="received",
                                    observed_on=date(2027, 1, 5))
    assert client.delete(f"{BASE}/submissions/{sub.id}/").status_code == 405


@pytest.mark.django_db
def test_submission_accept_and_query():
    admin, project, region = _setup()
    group = make_group(region)
    definition, version, assignment = make_form_assignment(region)
    client = _client(admin)
    # Accept path.
    sub = Submission.objects.create(form_version=version, region=region, status="received",
                                    observed_on=date(2027, 1, 5), group=group)
    obl = ReportingObligation.objects.create(assignment=assignment, group=group, region=region,
                                             due_date=date(2027, 1, 5), grace_until=date(2027, 1, 8),
                                             status="submitted", submission=sub)
    sub.obligation = obl
    sub.save(update_fields=["obligation"])
    resp = _json(client, "post", f"{BASE}/submissions/{sub.id}/accept/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "accepted"
    obl.refresh_from_db()
    assert obl.status == "accepted"
    # Query path: obligation stays submitted.
    sub2 = Submission.objects.create(form_version=version, region=region, status="received",
                                     observed_on=date(2027, 1, 6), group=group)
    obl2 = ReportingObligation.objects.create(assignment=assignment, group=group, region=region,
                                              due_date=date(2027, 1, 6), grace_until=date(2027, 1, 9),
                                              status="submitted", submission=sub2)
    sub2.obligation = obl2
    sub2.save(update_fields=["obligation"])
    resp = _json(client, "post", f"{BASE}/submissions/{sub2.id}/query/", {"message": "Photo unclear"})
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "queried"
    assert resp.json()["query_message"] == "Photo unclear"
    obl2.refresh_from_db()
    assert obl2.status == "submitted"


def _trained_distribution(admin, region, season_crop):
    """A planned distribution whose youth is trained and plot allocated."""
    from apps.inputs.models import InputDistribution
    youth = make_youth(region, phone="+254700000101")
    event = TrainingEvent.objects.create(
        training_type="youth", region=region, title="Youth training",
        starts_on=date(2027, 1, 1), ends_on=date(2027, 1, 3), status="completed")
    Attendance.objects.create(event=event, youth=youth, present=True, recorded_by=admin)
    site, store, item = make_site_store(region)
    move_stock(store=store, item=item, quantity=Decimal("100"), movement_type="receipt",
               moved_by=admin, reason="receipt")
    parcel, plot = make_parcel_plot(region)
    alloc = make_allocation(plot, season_crop, region, youth=youth)
    dist = InputDistribution.objects.create(
        code="DST-1", region=region, season_crop=season_crop, plot_allocation=alloc,
        youth=youth, store=store, status="planned")
    InputDistributionLine.objects.create(distribution=dist, item=item, quantity=Decimal("10"),
                                         unit_cost=Decimal("100"), total_cost=Decimal("1000"))
    return dist, store, item


@pytest.mark.django_db
def test_distribution_issue_moves_stock_and_acknowledge():
    admin, project, region = _setup()
    season_crop = make_season_crop(project, region)
    dist, store, item = _trained_distribution(admin, region, season_crop)
    client = _client(admin)
    resp = _json(client, "post", f"{BASE}/distributions/{dist.id}/issue/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "issued"
    assert StockBalance.objects.get(store=store, item=item).quantity_on_hand == Decimal("90")
    resp = _json(client, "post", f"{BASE}/distributions/{dist.id}/acknowledge/",
                 {"method": "signature", "name": "Amina Kamau"})
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "acknowledged"
    assert resp.json()["acknowledged_by_name"] == "Amina Kamau"


@pytest.mark.django_db
def test_distribution_issue_gate_blocks_untrained_youth():
    admin, project, region = _setup()
    season_crop = make_season_crop(project, region)
    youth = make_youth(region, phone="+254700000102")
    site, store, item = make_site_store(region)
    move_stock(store=store, item=item, quantity=Decimal("100"), movement_type="receipt",
               moved_by=admin, reason="receipt")
    parcel, plot = make_parcel_plot(region)
    alloc = make_allocation(plot, season_crop, region, youth=youth)
    dist = InputDistribution.objects.create(
        code="DST-2", region=region, season_crop=season_crop, plot_allocation=alloc,
        youth=youth, store=store, status="planned")
    InputDistributionLine.objects.create(distribution=dist, item=item, quantity=Decimal("5"))
    resp = _json(_client(admin), "post", f"{BASE}/distributions/{dist.id}/issue/")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "issue_gates_not_met"


@pytest.mark.django_db
def test_harvest_grade_and_aggregation_sell():
    admin, project, region = _setup()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    lot = make_lot(admin, region, season_crop, group=group, code="HVT-9", net_weight=None)
    client = _client(admin)
    resp = _json(client, "post", f"{BASE}/harvest-lots/{lot.id}/grade/",
                 {"grade": "A", "net_weight_kg": "800", "deduction_weight_kg": "20"})
    assert resp.status_code == 201, resp.content[:300]
    lot.refresh_from_db()
    assert lot.status == "graded"
    agg = Aggregation.objects.create(code="AGG-1", season_crop=season_crop, region=region,
                                     total_net_weight_kg=Decimal("800"), status="open")
    AggregationLot.objects.create(aggregation=agg, lot=lot)
    buyer = make_group(region)  # noqa - replaced below by a party
    from apps.people.models import RegisterParty
    party = RegisterParty.objects.create(party_type="buyer", name="Buyer Co", code="BUY-1", region=region)
    resp = _json(client, "post", f"{BASE}/aggregations/{agg.id}/sell/",
                 {"buyer_id": str(party.id), "price_per_kg": "50"})
    assert resp.status_code == 201, resp.content[:300]
    assert resp.json()["gross_amount"] == "40000.00"
    agg.refresh_from_db()
    lot.refresh_from_db()
    assert agg.status == "sold"
    assert lot.status == "sold"


def _settlement_setup(admin, region, season_crop):
    group = make_group(region)
    youths = [make_youth(region, first_name=f"M{i}", phone=f"+2547000002{i:02d}") for i in range(2)]
    for y in youths:
        GroupMembership.objects.create(group=group, youth=y)
    lot = make_lot(admin, region, season_crop, group=group, code="HVT-7")
    return group, youths, lot


@pytest.mark.django_db
def test_settlement_compute_via_api_with_snapshot():
    admin, project, region = _setup()
    season_crop = make_season_crop(project, region)
    group, youths, lot = _settlement_setup(admin, region, season_crop)
    setting = ConfigSetting.objects.create(key="harvest.price_per_kg", value_type="decimal")
    ConfigVersion.objects.create(setting=setting, scope_type="project", value=50,
                                 effective_from=date(2026, 1, 1), status="approved")
    resp = _json(_client(admin), "post", f"{BASE}/settlements/compute/",
                 {"lot_id": str(lot.id), "deductions": [{"label": "transport", "amount": "500"}]})
    assert resp.status_code == 201, resp.content[:400]
    body = resp.json()
    assert body["status"] == "computed"
    assert body["gross_amount"] == "40000.00"  # 800kg graded net x 50
    assert body["total_deductions"] == "500.00"
    assert body["net_payable"] == "39500.00"
    assert body["rule_snapshot"] is not None


@pytest.mark.django_db
def test_payment_approve_send_reverse_flow():
    admin, project, region = _setup()
    season_crop = make_season_crop(project, region)
    group, youths, lot = _settlement_setup(admin, region, season_crop)
    maker = make_user(email="maker@example.org", username="maker")
    approver = make_user(email="approver@example.org", username="approver")
    StaffRegionScope.objects.create(staff=maker, region=region, scope_level="operate")
    StaffRegionScope.objects.create(staff=approver, region=region, scope_level="operate")
    # Compute as maker, approve as approver, approve/send payment as maker.
    resp = _json(_client(maker), "post", f"{BASE}/settlements/compute/",
                 {"lot_id": str(lot.id), "price_per_kg": "50", "deductions": []})
    assert resp.status_code == 201, resp.content[:300]
    settlement_id = resp.json()["id"]
    resp = _json(_client(approver), "post", f"{BASE}/settlements/{settlement_id}/approve/")
    assert resp.status_code == 200, resp.content[:300]
    instructions = resp.json()["payment_instructions"]
    assert len(instructions) == 2
    instruction_id = instructions[0]["id"]
    resp = _json(_client(maker), "post", f"{BASE}/payments/{instruction_id}/approve/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "approved"
    resp = _json(_client(maker), "post", f"{BASE}/payments/batch/",
                 {"instruction_ids": [i["id"] for i in instructions]})
    assert resp.status_code == 201, resp.content[:300]
    assert resp.json()["total_amount"] == "40000.00"
    resp = _json(_client(maker), "post", f"{BASE}/payments/{instruction_id}/send/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "sent"
    resp = _json(_client(maker), "post", f"{BASE}/payments/{instruction_id}/reverse/",
                 {"reason": "wrong phone"})
    assert resp.status_code == 201, resp.content[:300]
    assert Decimal(resp.json()["amount"]) == -Decimal("20000.00")
    assert PaymentInstruction.objects.get(pk=instruction_id).status == "reversed"


@pytest.mark.django_db
def test_journal_post_reverse_and_closed_period_rejection():
    admin, project, region = _setup()
    from apps.accounting.models import Account, AccountingPeriod, JournalEntry, JournalLine
    cash = Account.objects.create(code="1001", name="Cash", account_type="asset")
    income = Account.objects.create(code="4001", name="Sales", account_type="income")
    period = AccountingPeriod.objects.create(year=2027, month=1, status="open")
    client = _client(admin)
    entry = JournalEntry.objects.create(code="JRN-1", period=period, entry_date=date(2027, 1, 10),
                                        description="Sale", status="draft")
    JournalLine.objects.create(entry=entry, account=cash, debit=Decimal("1000"), credit=Decimal("0"))
    JournalLine.objects.create(entry=entry, account=income, debit=Decimal("0"), credit=Decimal("1000"))
    resp = _json(client, "post", f"{BASE}/journals/{entry.id}/post/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "posted"
    resp = _json(client, "post", f"{BASE}/journals/{entry.id}/reverse/")
    assert resp.status_code == 201, resp.content[:300]
    assert resp.json()["reversal_of"] == str(entry.id)
    entry.refresh_from_db()
    assert entry.status == "reversed"
    # Closed period: a draft journal cannot be posted, and a period with
    # draft journals cannot be closed.
    period2 = AccountingPeriod.objects.create(year=2027, month=2, status="closed")
    entry2 = JournalEntry.objects.create(code="JRN-2", period=period2, entry_date=date(2027, 2, 10),
                                         description="Late", status="draft")
    JournalLine.objects.create(entry=entry2, account=cash, debit=Decimal("10"), credit=Decimal("0"))
    JournalLine.objects.create(entry=entry2, account=income, debit=Decimal("0"), credit=Decimal("10"))
    resp = _json(client, "post", f"{BASE}/journals/{entry2.id}/post/")
    assert resp.status_code == 409
    period3 = AccountingPeriod.objects.create(year=2027, month=3, status="open")
    JournalEntry.objects.create(code="JRN-3", period=period3, entry_date=date(2027, 3, 10),
                                description="Draft", status="draft")
    resp = _json(client, "post", f"{BASE}/accounting-periods/{period3.id}/close/")
    assert resp.status_code == 409
    period4 = AccountingPeriod.objects.create(year=2027, month=4, status="open")
    resp = _json(client, "post", f"{BASE}/accounting-periods/{period4.id}/close/")
    assert resp.status_code == 200
    assert resp.json()["status"] == "closed"


@pytest.mark.django_db
def test_config_approve_maker_checker_and_effective():
    admin, project, region = _setup()
    maker = make_user(email="cmaker@example.org", username="cmaker")
    approver = make_user(email="capprover@example.org", username="capprover")
    setting = ConfigSetting.objects.create(key="inputs.recovery_mode", value_type="string")
    version = ConfigVersion.objects.create(setting=setting, scope_type="project", value="grant",
                                           effective_from=date(2026, 1, 1), status="draft",
                                           created_by=maker)
    # Maker cannot approve their own version.
    resp = _json(_client(maker), "post", f"{BASE}/config-versions/{version.id}/approve/")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "maker_checker"
    resp = _json(_client(approver), "post", f"{BASE}/config-versions/{version.id}/approve/")
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "approved"
    resp = _client(admin).get(f"{BASE}/config/effective/?key=inputs.recovery_mode")
    assert resp.status_code == 200
    assert resp.json()["value"] == "grant"
    assert resp.json()["provenance"]["scope"] == "project"


@pytest.mark.django_db
def test_approval_decide_maker_checker():
    admin, project, region = _setup()
    requester = make_user(email="req@example.org", username="req")
    decider = make_user(email="dec@example.org", username="dec")
    req = ApprovalRequest.objects.create(subject_type="Settlement", subject_id="x",
                                         action="approve", payload={}, requested_by=requester,
                                         status="pending")
    resp = _json(_client(requester), "post", f"{BASE}/approvals/{req.id}/decide/",
                 {"decision": "approved", "reason": "ok"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "maker_checker"
    resp = _json(_client(decider), "post", f"{BASE}/approvals/{req.id}/decide/",
                 {"decision": "approved", "reason": "ok"})
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["status"] == "approved"
    # No direct create of approval requests.
    resp = _json(_client(admin), "post", f"{BASE}/approvals/",
                 {"subject_type": "X", "subject_id": "y", "action": "approve"})
    assert resp.status_code == 405


@pytest.mark.django_db
def test_obligation_generate_idempotent_and_summary():
    admin, project, region = _setup()
    make_group(region)
    definition, version, assignment = make_form_assignment(region)
    client = _client(admin)
    resp = _json(client, "post", f"{BASE}/obligations/generate/", {"assignment_id": str(assignment.id)})
    assert resp.status_code == 200, resp.content[:300]
    assert resp.json()["created"] > 0
    resp2 = _json(client, "post", f"{BASE}/obligations/generate/", {"assignment_id": str(assignment.id)})
    assert resp2.status_code == 200
    assert resp2.json()["created"] == 0
    resp = client.get(f"{BASE}/obligations/summary/?group_by=region")
    assert resp.status_code == 200
    assert resp.json()
    assert resp.json()[0]["group"] == "Region"
    resp = client.get(f"{BASE}/obligations/summary/?group_by=crop")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_audit_read_only_and_documents_versioned():
    admin, project, region = _setup()
    log_audit(actor_type="staff", actor_id=str(admin.id), action="youth.created",
              entity_type="Youth", entity_id="YTH-1")
    client = _client(admin)
    resp = client.get(f"{BASE}/audit-logs/?entity_type=Youth&action=youth.created")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    resp = _json(client, "post", f"{BASE}/audit-logs/",
                 {"actor_type": "staff", "actor_id": "x", "action": "a",
                  "entity_type": "Youth", "entity_id": "y"})
    assert resp.status_code == 405
    log = client.get(f"{BASE}/audit-logs/").json()["results"][0]
    assert client.delete(f"{BASE}/audit-logs/{log['id']}/").status_code == 405
    resp = _json(client, "post", f"{BASE}/documents/",
                 {"title": "Lease", "category": "land", "uploaded_by": str(admin.id)})
    assert resp.status_code == 201, resp.content[:300]
    doc_id = resp.json()["id"]
    resp = _json(client, "post", f"{BASE}/documents/",
                 {"title": "Lease v2", "category": "land", "uploaded_by": str(admin.id),
                  "supersedes": doc_id})
    assert resp.status_code == 201
    assert resp.json()["version_no"] == 2
    assert resp.json()["supersedes"] == doc_id


@pytest.mark.django_db
def test_sync_health_shape_and_region_dashboard():
    admin, project, region = _setup()
    make_youth(region)
    client = _client(admin)
    resp = client.get(f"{BASE}/sync-health/")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) >= {"unprocessed_outbox_events", "recent_sync_batches",
                         "failed_payments", "last_obligation_sweep_at"}
    assert body["unprocessed_outbox_events"] == 0
    resp = client.get(f"{BASE}/dashboard/region/{region.id}/")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) >= {"completeness", "stock", "issues", "budget"}
    assert body["completeness"]["youths_total"] == 1
    # Scoped staff from another region cannot see the dashboard.
    _, region_b = make_project_region(project_code="P2", region_code="R02")
    staff = _scoped_staff(region_b, email="other@example.org", username="other")
    assert _client(staff).get(f"{BASE}/dashboard/region/{region.id}/").status_code == 404


@pytest.mark.django_db
def test_calendar_list_and_ics_export():
    admin, project, region = _setup()
    CalendarEvent.objects.create(
        title="Training day", event_type="training", region=region, owner=admin,
        starts_at=timezone.now() + timedelta(days=1),
        ends_at=timezone.now() + timedelta(days=1, hours=2))
    client = _client(admin)
    resp = client.get(f"{BASE}/calendar/?type=training")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    resp = client.get(f"{BASE}/calendar/export.ics")
    assert resp.status_code == 200
    assert resp["Content-Type"].startswith("text/calendar")
    assert b"BEGIN:VCALENDAR" in resp.content
    assert b"Training day" in resp.content


@pytest.mark.django_db
def test_search_and_status_filter():
    admin, project, region = _setup()
    make_youth(region, first_name="Amina")
    make_youth(region, first_name="Brian", phone="+254700000099")
    client = _client(admin)
    resp = client.get(f"{BASE}/youths/?search=Amina")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    resp = client.get(f"{BASE}/youths/?status=registered")
    assert resp.status_code == 200
    assert resp.json()["count"] == 2
