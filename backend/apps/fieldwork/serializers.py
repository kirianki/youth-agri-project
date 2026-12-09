from rest_framework import serializers
from .models import FieldVisit, Issue, Intervention
class FieldVisitSerializer(serializers.ModelSerializer):
    class Meta: model = FieldVisit; fields = "__all__"
class IssueSerializer(serializers.ModelSerializer):
    class Meta: model = Issue; fields = "__all__"
class InterventionSerializer(serializers.ModelSerializer):
    class Meta: model = Intervention; fields = "__all__"
