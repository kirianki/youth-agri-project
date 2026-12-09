"""Plot allocation: total allocated area must not exceed parcel area (15).
Service locks the parcel row inside the transaction."""
from django.db import transaction
from django.db.models import Sum
from .models import PlotAllocation
class AllocationError(ValueError): pass
def allocate_plot(*, plot, season_crop, region, group=None, youth=None, allocated_area_ha, created_by=None):
    with transaction.atomic():
        parcel = plot.parcel
        total = PlotAllocation.objects.select_for_update().filter(plot__parcel=parcel, status="active").aggregate(s=Sum("allocated_area_ha"))["s"] or 0
        if total + allocated_area_ha > parcel.area_ha:
            raise AllocationError(f"Allocation would exceed parcel area {parcel.area_ha} ha")
        return PlotAllocation.objects.create(plot=plot, season_crop=season_crop, region=region,
            group=group, youth=youth, allocated_area_ha=allocated_area_ha, created_by=created_by)
