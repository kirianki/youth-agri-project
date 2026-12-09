from rest_framework import serializers
from .models import Project, Region, Site
class ProjectSerializer(serializers.ModelSerializer):
    class Meta: model = Project; fields = "__all__"
class RegionSerializer(serializers.ModelSerializer):
    class Meta: model = Region; fields = "__all__"
class SiteSerializer(serializers.ModelSerializer):
    class Meta: model = Site; fields = "__all__"
