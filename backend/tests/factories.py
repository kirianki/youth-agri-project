"""Shared test helpers: plain ORM creation, no fixtures, unique codes per test.

Every helper takes explicit arguments with sane defaults so each test file
stays readable. pytest-django rolls the DB back per test, so fixed codes
like "P1"/"R01" are safe to reuse across tests.
"""
from datetime import date
from decimal import Decimal

from apps.accounts.models import StaffUser
from apps.geography.models import Project, Region, Site
from apps.land.models import Parcel, Plot, PlotAllocation
from apps.people.models import Group, RegisterParty, Youth
from apps.people.services import create_group, register_youth
from apps.seasons.models import Crop, Season, SeasonCrop


def make_user(email="staff@example.org", username="staff", superuser=False):
    user = StaffUser.objects.create_user(email=email, username=username, password="password123")
    if superuser:
        user.is_superuser = True
        user.is_staff = True
        user.save(update_fields=["is_superuser", "is_staff"])
    return user


def make_project_region(project_code="P1", region_code="R01", county=""):
    project = Project.objects.create(
        name="Project", code=project_code, start_date=date(2026, 1, 1), end_date=date(2029, 1, 1)
    )
    region = Region.objects.create(project=project, name="Region", code=region_code, county=county)
    return project, region


def make_season_crop(project, region, crop_code="MZ", crop_name="Maize"):
    crop = Crop.objects.create(name=crop_name, code=crop_code)
    season = Season.objects.create(
        project=project, name="2027 Long Rains", starts_on=date(2027, 3, 1), ends_on=date(2027, 8, 31)
    )
    return SeasonCrop.objects.create(season=season, crop=crop, region=region)


def make_youth(region, first_name="Amina", last_name="Kamau", phone="+254700000001", **extra):
    return register_youth(
        region=region, first_name=first_name, last_name=last_name, phone_e164=phone, **extra
    )


def make_youths(region, count, phone_prefix="+2547000000"):
    return [
        make_youth(region, first_name=f"Youth{i}", phone=f"{phone_prefix}{i:02d}")
        for i in range(count)
    ]


def make_group(region, name="Group 1", target_size=10):
    return create_group(region=region, name=name, target_size=target_size)


def make_landowner(region, code="OWN-1"):
    return RegisterParty.objects.create(party_type="landowner", name="Owner", code=code, region=region)


def make_parcel_plot(region, parcel_code="PAR-1", plot_code="PLT-1", area_ha=Decimal("2.0")):
    owner = make_landowner(region)
    parcel = Parcel.objects.create(code=parcel_code, region=region, landowner=owner, area_ha=area_ha)
    plot = Plot.objects.create(code=plot_code, parcel=parcel, region=region, area_ha=area_ha)
    return parcel, plot


def make_allocation(plot, season_crop, region, group=None, youth=None, area_ha=Decimal("2.0")):
    return PlotAllocation.objects.create(
        plot=plot, season_crop=season_crop, region=region, group=group, youth=youth,
        allocated_area_ha=area_ha,
    )


def make_lot(user, region, season_crop, group=None, code="HVT-1",
             gross_weight=Decimal("820"), net_weight=Decimal("800")):
    """A harvest lot with a grading result (net_weight=None skips grading)."""
    from apps.harvest.models import GradingResult, HarvestLot

    parcel, plot = make_parcel_plot(region)
    alloc = make_allocation(plot, season_crop, region, group=group)
    lot = HarvestLot.objects.create(
        code=code, region=region, season_crop=season_crop, plot_allocation=alloc, group=group,
        collected_on=date(2027, 8, 1), gross_weight_kg=gross_weight, received_by=user,
    )
    if net_weight is not None:
        GradingResult.objects.create(
            lot=lot, grade="A", net_weight_kg=net_weight,
            deduction_weight_kg=gross_weight - net_weight, graded_by=user,
        )
    return lot


def make_site_store(region, site_name="Store site", store_name="Main store"):
    from apps.geography.models import Site
    from apps.inputs.models import InputItem, Store

    site = Site.objects.create(region=region, name=site_name)
    store = Store.objects.create(site=site, region=region, name=store_name)
    item = InputItem.objects.create(code="SEED-1", name="Maize seed", category="seed")
    return site, store, item


def make_form_assignment(region, slug="crop-report"):
    from apps.forms.models import FormAssignment, FormDefinition, FormVersion

    definition = FormDefinition.objects.create(slug=slug, title_en="Crop report", purpose="crop_report")
    version = FormVersion.objects.create(definition=definition, version_no=1, schema={}, status="published")
    assignment = FormAssignment.objects.create(
        form_version=version, scope_type="region", region=region,
        starts_on=date(2027, 1, 1), schedule_rule={},
    )
    return definition, version, assignment
