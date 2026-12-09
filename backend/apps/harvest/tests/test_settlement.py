import pytest
from decimal import Decimal
from apps.geography.models import Project, Region
from apps.seasons.models import Crop, Season, SeasonCrop
from apps.people.models import Youth, Group
from apps.land.models import Parcel, Plot, PlotAllocation
from apps.people.models import RegisterParty
from apps.accounts.models import StaffUser
from apps.harvest.models import HarvestLot, GradingResult, Settlement
from apps.harvest.services import compute_settlement
from tests.factories import (
    make_group, make_lot, make_project_region, make_season_crop, make_user, make_youths,
)


@pytest.mark.django_db
def test_settlement_worked_example():
    # Design §38 example: 800 kg x KES 50 = 40,000; deductions 7,000; net 33,000; 10 x 3,300
    u = StaffUser.objects.create_user(email="s@example.org", username="s", password="x"*12)
    p = Project.objects.create(name="P", code="P1", start_date="2026-01-01", end_date="2029-01-01")
    r = Region.objects.create(project=p, name="R", code="R01")
    crop = Crop.objects.create(name="Maize", code="MZ")
    season = Season.objects.create(project=p, name="2027 Long Rains", starts_on="2027-03-01", ends_on="2027-08-31")
    sc = SeasonCrop.objects.create(season=season, crop=crop, region=r)
    g = Group.objects.create(code="GRP-R01-001", region=r, name="Group 1")
    members = [Youth.objects.create(code=f"YTH-{i:06d}", region=r, first_name="A", last_name="B", phone_e164=f"+2547000000{i:02d}") for i in range(10)]
    party = RegisterParty.objects.create(party_type="landowner", name="Owner", code="OWN-1")
    parcel = Parcel.objects.create(code="PAR-1", region=r, landowner=party, area_ha=Decimal("2.0"))
    plot = Plot.objects.create(code="PLT-1", parcel=parcel, region=r, area_ha=Decimal("2.0"))
    alloc = PlotAllocation.objects.create(plot=plot, season_crop=sc, region=r, group=g, allocated_area_ha=Decimal("2.0"))
    lot = HarvestLot.objects.create(code="HVT-1", region=r, season_crop=sc, plot_allocation=alloc, group=g, collected_on="2027-08-01", gross_weight_kg=Decimal("820"), received_by=u)
    GradingResult.objects.create(lot=lot, grade="A", net_weight_kg=Decimal("800"), deduction_weight_kg=Decimal("20"), graded_by=u)
    s = compute_settlement(lot=lot, price_per_kg=Decimal("50"),
        deductions=[("Input deduction", Decimal("6000")), ("Transport", Decimal("1000"))], members=members, computed_by=u)
    assert s.gross_amount == Decimal("40000"); assert s.net_payable == Decimal("33000")
    shares = list(s.lines.filter(line_type="youth_share").values_list("amount", flat=True))
    assert shares == [Decimal("3300")] * 10


def _settlement_setup(member_count=3):
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    members = make_youths(region, member_count)
    lot = make_lot(user, region, season_crop, group=group)
    return user, region, season_crop, group, members, lot


@pytest.mark.django_db
def test_settlement_deduction_lines_are_negative_and_totalled():
    user, _region, _sc, _group, members, lot = _settlement_setup(member_count=10)
    settlement = compute_settlement(
        lot=lot, price_per_kg=Decimal("50"),
        deductions=[("Input deduction", Decimal("6000")), ("Transport", Decimal("1000"))],
        members=members, computed_by=user,
    )
    assert settlement.status == "computed"
    assert settlement.gross_amount == Decimal("40000")
    assert settlement.total_deductions == Decimal("7000")
    assert settlement.net_payable == Decimal("33000")
    gross_line = settlement.lines.get(line_type="gross")
    assert gross_line.amount == Decimal("40000")
    deductions = list(settlement.lines.filter(line_type="other_deduction").values_list("amount", flat=True))
    assert deductions == [Decimal("-6000"), Decimal("-1000")]
    assert sum(deductions, Decimal("0")) == Decimal("-7000")


@pytest.mark.django_db
def test_settlement_rounding_three_members_on_kes_5000_net():
    # 100 kg net x KES 50 = 5,000; 5,000 / 3 = 1,666.67 (x3 = 5,000.01),
    # so the residual -0.01 goes to the first (largest) share as 1,666.66.
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    members = make_youths(region, 3)
    lot = make_lot(user, region, season_crop, group=group,
                   gross_weight=Decimal("100"), net_weight=Decimal("100"))
    settlement = compute_settlement(lot=lot, price_per_kg=Decimal("50"), deductions=[],
                                    members=members, computed_by=user)
    assert settlement.gross_amount == Decimal("5000")
    assert settlement.net_payable == Decimal("5000")
    shares = list(settlement.lines.filter(line_type="youth_share").values_list("amount", flat=True))
    assert shares == [Decimal("1666.66"), Decimal("1666.67"), Decimal("1666.67")]
    assert sum(shares, Decimal("0")) == Decimal("5000")
    rounding = list(settlement.lines.filter(line_type="rounding").values_list("amount", flat=True))
    assert rounding == [Decimal("-0.01")]


@pytest.mark.django_db
def test_settlement_exact_split_has_no_rounding_line():
    user, _region, _sc, _group, members, lot = _settlement_setup(member_count=4)
    # 800 kg x 50 = 40,000; no deductions; 40,000 / 4 = 10,000 exactly.
    settlement = compute_settlement(lot=lot, price_per_kg=Decimal("50"), deductions=[],
                                    members=members, computed_by=user)
    shares = list(settlement.lines.filter(line_type="youth_share").values_list("amount", flat=True))
    assert shares == [Decimal("10000")] * 4
    assert settlement.lines.filter(line_type="rounding").count() == 0


@pytest.mark.django_db
def test_settlement_negative_net_rejected_and_creates_nothing():
    user, _region, _sc, _group, members, lot = _settlement_setup(member_count=2)
    with pytest.raises(ValueError):
        compute_settlement(lot=lot, price_per_kg=Decimal("50"),
                           deductions=[("Huge deduction", Decimal("50000"))],
                           members=members, computed_by=user)
    assert Settlement.objects.count() == 0


@pytest.mark.django_db
def test_settlement_duplicate_for_same_lot_rejected():
    user, _region, _sc, _group, members, lot = _settlement_setup(member_count=2)
    compute_settlement(lot=lot, price_per_kg=Decimal("50"), deductions=[],
                       members=members, computed_by=user)
    with pytest.raises(ValueError):
        compute_settlement(lot=lot, price_per_kg=Decimal("50"), deductions=[],
                           members=members, computed_by=user)
    assert Settlement.objects.filter(lot=lot).count() == 1


@pytest.mark.django_db
def test_settlement_zero_members_has_gross_and_deduction_lines_only():
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    lot = make_lot(user, region, season_crop, group=group)
    settlement = compute_settlement(
        lot=lot, price_per_kg=Decimal("50"),
        deductions=[("Transport", Decimal("1000"))], members=[], computed_by=user,
    )
    assert settlement.gross_amount == Decimal("40000")
    assert settlement.net_payable == Decimal("39000")
    assert settlement.lines.filter(line_type="youth_share").count() == 0
    assert settlement.lines.filter(line_type="gross").count() == 1
    assert settlement.lines.filter(line_type="other_deduction").count() == 1


@pytest.mark.django_db
def test_settlement_uses_graded_net_weight_not_gross():
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    members = make_youths(region, 1)
    # Gross 1,000 kg but graded net only 900 kg: 900 x KES 10 = 9,000, not 10,000.
    lot = make_lot(user, region, season_crop, group=group,
                   gross_weight=Decimal("1000"), net_weight=Decimal("900"))
    settlement = compute_settlement(lot=lot, price_per_kg=Decimal("10"), deductions=[],
                                    members=members, computed_by=user)
    assert settlement.gross_amount == Decimal("9000")
    assert settlement.net_payable == Decimal("9000")


@pytest.mark.django_db
def test_settlement_without_grading_uses_gross_weight():
    user = make_user()
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    members = make_youths(region, 1)
    lot = make_lot(user, region, season_crop, group=group,
                   gross_weight=Decimal("500"), net_weight=None)
    settlement = compute_settlement(lot=lot, price_per_kg=Decimal("20"), deductions=[],
                                    members=members, computed_by=user)
    assert settlement.gross_amount == Decimal("10000")
    assert settlement.net_payable == Decimal("10000")
