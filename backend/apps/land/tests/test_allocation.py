import pytest
from decimal import Decimal
from django.db import IntegrityError, transaction
from django.utils import timezone
from apps.geography.models import Project, Region
from apps.people.models import RegisterParty
from apps.land.models import Lease, Parcel, Plot
from apps.land.services import allocate_plot, AllocationError
from tests.factories import (
    make_group, make_landowner, make_parcel_plot, make_project_region,
    make_season_crop, make_youth,
)


@pytest.mark.django_db
def test_allocation_cannot_exceed_parcel_area():
    p = Project.objects.create(name="P", code="P1", start_date="2026-01-01", end_date="2029-01-01")
    r = Region.objects.create(project=p, name="R", code="R01")
    party = RegisterParty.objects.create(party_type="landowner", name="Owner", code="OWN-1")
    parcel = Parcel.objects.create(code="PAR-1", region=r, landowner=party, area_ha=Decimal("2.0"))
    plot = Plot.objects.create(code="PLT-1", parcel=parcel, region=r, area_ha=Decimal("2.0"))
    with pytest.raises(AllocationError):
        allocate_plot(plot=plot, season_crop=None, region=r, allocated_area_ha=Decimal("3.0"))


@pytest.mark.django_db
def test_allocation_cumulative_across_plots_on_one_parcel():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    parcel, plot1 = make_parcel_plot(region)
    plot2 = Plot.objects.create(code="PLT-2", parcel=parcel, region=region, area_ha=Decimal("2.0"))
    group = make_group(region)
    # 1.5 ha on plot 1, then 0.6 ha on plot 2: each fits alone, together 2.1 > 2.0.
    allocate_plot(plot=plot1, season_crop=season_crop, region=region, group=group,
                  allocated_area_ha=Decimal("1.5"))
    with pytest.raises(AllocationError):
        allocate_plot(plot=plot2, season_crop=season_crop, region=region, group=group,
                      allocated_area_ha=Decimal("0.6"))


@pytest.mark.django_db
def test_allocation_exactly_at_parcel_limit_succeeds():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    parcel, plot1 = make_parcel_plot(region)
    plot2 = Plot.objects.create(code="PLT-2", parcel=parcel, region=region, area_ha=Decimal("2.0"))
    group = make_group(region)
    allocate_plot(plot=plot1, season_crop=season_crop, region=region, group=group,
                  allocated_area_ha=Decimal("1.2"))
    second = allocate_plot(plot=plot2, season_crop=season_crop, region=region, group=group,
                           allocated_area_ha=Decimal("0.8"))
    assert second.status == "active"
    assert second.allocated_area_ha == Decimal("0.8")


@pytest.mark.django_db
def test_allocation_duplicate_active_per_plot_and_season_rejected():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    _, plot = make_parcel_plot(region)
    group = make_group(region)
    allocate_plot(plot=plot, season_crop=season_crop, region=region, group=group,
                  allocated_area_ha=Decimal("1.0"))
    # Area check passes (1.0 + 0.5 <= 2.0) but the unique active allocation does not.
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            allocate_plot(plot=plot, season_crop=season_crop, region=region, group=group,
                          allocated_area_ha=Decimal("0.5"))


@pytest.mark.django_db
def test_allocation_exactly_one_owner():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    _, plot = make_parcel_plot(region)
    group = make_group(region)
    youth = make_youth(region)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            allocate_plot(plot=plot, season_crop=season_crop, region=region,
                          group=group, youth=youth, allocated_area_ha=Decimal("1.0"))
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            allocate_plot(plot=plot, season_crop=season_crop, region=region,
                          allocated_area_ha=Decimal("1.0"))


@pytest.mark.django_db
def test_allocation_to_individual_youth_succeeds():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    _, plot = make_parcel_plot(region)
    youth = make_youth(region)
    alloc = allocate_plot(plot=plot, season_crop=season_crop, region=region, youth=youth,
                          allocated_area_ha=Decimal("1.0"))
    assert alloc.youth == youth
    assert alloc.group is None


@pytest.mark.django_db
def test_lease_end_before_start_rejected():
    _, region = make_project_region()
    owner = make_landowner(region)
    parcel = Parcel.objects.create(code="PAR-1", region=region, landowner=owner, area_ha=Decimal("2.0"))
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Lease.objects.create(code="LSE-1", parcel=parcel, region=region,
                                 starts_on="2027-01-01", ends_on="2026-12-31")


@pytest.mark.django_db
def test_lease_same_day_start_and_end_allowed():
    _, region = make_project_region()
    owner = make_landowner(region)
    parcel = Parcel.objects.create(code="PAR-1", region=region, landowner=owner, area_ha=Decimal("2.0"))
    lease = Lease.objects.create(code="LSE-1", parcel=parcel, region=region,
                                 starts_on="2027-01-01", ends_on="2027-01-01")
    assert lease.ends_on == lease.starts_on
