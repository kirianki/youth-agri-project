from rest_framework import serializers
from .models import Parcel, Lease, Plot, PlotAllocation
class ParcelSerializer(serializers.ModelSerializer):
    class Meta: model = Parcel; fields = "__all__"
class LeaseSerializer(serializers.ModelSerializer):
    class Meta: model = Lease; fields = "__all__"
class PlotSerializer(serializers.ModelSerializer):
    class Meta: model = Plot; fields = "__all__"
class PlotAllocationSerializer(serializers.ModelSerializer):
    class Meta: model = PlotAllocation; fields = "__all__"
