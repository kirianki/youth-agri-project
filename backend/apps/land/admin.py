from django.contrib import admin
from .models import Parcel, Lease, Plot, PlotAllocation, LeasePaymentSchedule
for m in (Parcel, Lease, Plot, PlotAllocation, LeasePaymentSchedule): admin.site.register(m)
