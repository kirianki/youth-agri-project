import pytest
from decimal import Decimal
from django.db import IntegrityError, transaction
from apps.geography.models import Project, Region, Site
from apps.inputs.models import InputDistribution, InputItem, StockBalance, StockMovement, Store
from apps.inputs.services import move_stock, InsufficientStock
from apps.accounts.models import StaffUser
from tests.factories import (
    make_allocation, make_group, make_landowner, make_parcel_plot, make_project_region,
    make_season_crop, make_site_store, make_user, make_youth,
)


@pytest.mark.django_db
def test_stock_cannot_go_negative_without_override():
    u = StaffUser.objects.create_user(email="s@example.org", username="s", password="x"*12)
    p = Project.objects.create(name="P", code="P1", start_date="2026-01-01", end_date="2029-01-01")
    r = Region.objects.create(project=p, name="R", code="R01")
    site = Site.objects.create(region=r, name="Store site")
    store = Store.objects.create(site=site, region=r, name="Main store")
    item = InputItem.objects.create(code="SEED-1", name="Maize seed", category="seed")
    with pytest.raises(InsufficientStock):
        move_stock(store=store, item=item, quantity=Decimal("-1"), movement_type="issue", moved_by=u)
    move_stock(store=store, item=item, quantity=Decimal("10"), movement_type="receipt", moved_by=u)
    move_stock(store=store, item=item, quantity=Decimal("-4"), movement_type="issue", moved_by=u)
    from apps.inputs.models import StockBalance
    assert StockBalance.objects.get(store=store, item=item).quantity_on_hand == Decimal("6")


@pytest.mark.django_db
def test_stock_audited_override_can_go_negative():
    _, region = make_project_region()
    _, store, item = make_site_store(region)
    mover = make_user(email="mover@example.org", username="mover")
    approver = make_user(email="approver@example.org", username="approver")
    movement = move_stock(store=store, item=item, quantity=Decimal("-5"), movement_type="issue",
                          moved_by=mover, override_approved_by=approver, reason="emergency issue")
    assert StockBalance.objects.get(store=store, item=item).quantity_on_hand == Decimal("-5")
    assert movement.override_approved_by == approver
    assert movement.reason == "emergency issue"


@pytest.mark.django_db
def test_stock_failed_issue_leaves_balance_and_no_movement():
    _, region = make_project_region()
    _, store, item = make_site_store(region)
    mover = make_user()
    move_stock(store=store, item=item, quantity=Decimal("3"), movement_type="receipt", moved_by=mover)
    with pytest.raises(InsufficientStock):
        move_stock(store=store, item=item, quantity=Decimal("-4"), movement_type="issue", moved_by=mover)
    assert StockBalance.objects.get(store=store, item=item).quantity_on_hand == Decimal("3")
    assert StockMovement.objects.filter(store=store, item=item).count() == 1


@pytest.mark.django_db
def test_stock_receipt_then_issue_to_zero_then_blocked():
    _, region = make_project_region()
    _, store, item = make_site_store(region)
    mover = make_user()
    move_stock(store=store, item=item, quantity=Decimal("10"), movement_type="receipt", moved_by=mover)
    move_stock(store=store, item=item, quantity=Decimal("-4"), movement_type="issue", moved_by=mover)
    move_stock(store=store, item=item, quantity=Decimal("-6"), movement_type="issue", moved_by=mover)
    assert StockBalance.objects.get(store=store, item=item).quantity_on_hand == Decimal("0")
    with pytest.raises(InsufficientStock):
        move_stock(store=store, item=item, quantity=Decimal("-1"), movement_type="issue", moved_by=mover)


@pytest.mark.django_db
def test_stock_balances_tracked_per_batch():
    _, region = make_project_region()
    _, store, item = make_site_store(region)
    mover = make_user()
    move_stock(store=store, item=item, quantity=Decimal("10"), movement_type="receipt",
               moved_by=mover, batch_no="B1")
    move_stock(store=store, item=item, quantity=Decimal("5"), movement_type="receipt",
               moved_by=mover, batch_no="B2")
    move_stock(store=store, item=item, quantity=Decimal("-3"), movement_type="issue",
               moved_by=mover, batch_no="B1")
    assert StockBalance.objects.get(store=store, item=item, batch_no="B1").quantity_on_hand == Decimal("7")
    assert StockBalance.objects.get(store=store, item=item, batch_no="B2").quantity_on_hand == Decimal("5")
    # The default (unbatched) balance is a separate row and was never touched.
    assert StockBalance.objects.filter(store=store, item=item, batch_no="").count() == 0


@pytest.mark.django_db
def test_stock_movement_records_source_and_mover():
    _, region = make_project_region()
    _, store, item = make_site_store(region)
    mover = make_user()
    movement = move_stock(store=store, item=item, quantity=Decimal("10"), movement_type="receipt",
                          moved_by=mover, source_type="purchase_order", source_id="PO-1")
    assert movement.moved_by == mover
    assert movement.source_type == "purchase_order"
    assert movement.source_id == "PO-1"
    assert movement.moved_at is not None


def _distribution_setup():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    _, plot = make_parcel_plot(region)
    group = make_group(region)
    alloc = make_allocation(plot, season_crop, region, group=group)
    _, store, _ = make_site_store(region)
    return region, season_crop, alloc, store, group


@pytest.mark.django_db
def test_distribution_both_targets_rejected():
    region, season_crop, alloc, store, group = _distribution_setup()
    youth = make_youth(region)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            InputDistribution.objects.create(
                code="DIST-1", region=region, season_crop=season_crop, plot_allocation=alloc,
                group=group, youth=youth, store=store,
            )


@pytest.mark.django_db
def test_distribution_neither_target_rejected():
    region, season_crop, alloc, store, _group = _distribution_setup()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            InputDistribution.objects.create(
                code="DIST-1", region=region, season_crop=season_crop, plot_allocation=alloc,
                store=store,
            )


@pytest.mark.django_db
def test_distribution_group_target_ok():
    region, season_crop, alloc, store, group = _distribution_setup()
    dist = InputDistribution.objects.create(
        code="DIST-1", region=region, season_crop=season_crop, plot_allocation=alloc,
        group=group, store=store,
    )
    assert dist.status == "planned"
    assert dist.recovery_mode == "deduction"
