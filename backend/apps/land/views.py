from apps.core.views import ScopedModelViewSet
from .models import Parcel, Lease, Plot, PlotAllocation
from .serializers import ParcelSerializer, LeaseSerializer, PlotSerializer, PlotAllocationSerializer
class ParcelViewSet(ScopedModelViewSet):
    queryset = Parcel.objects.filter(is_deleted=False); serializer_class = ParcelSerializer
class LeaseViewSet(ScopedModelViewSet):
    queryset = Lease.objects.filter(is_deleted=False); serializer_class = LeaseSerializer
class PlotViewSet(ScopedModelViewSet):
    queryset = Plot.objects.filter(is_deleted=False); serializer_class = PlotSerializer
class PlotAllocationViewSet(ScopedModelViewSet):
    queryset = PlotAllocation.objects.filter(is_deleted=False); serializer_class = PlotAllocationSerializer
