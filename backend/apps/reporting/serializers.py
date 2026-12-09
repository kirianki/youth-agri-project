from rest_framework import serializers
from .models import Indicator, ReportDraft
class ReportDraftSerializer(serializers.ModelSerializer):
    class Meta: model = ReportDraft; fields = "__all__"
class IndicatorSerializer(serializers.ModelSerializer):
    class Meta: model = Indicator; fields = "__all__"
