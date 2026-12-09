from rest_framework import serializers
from .models import ConfigSetting, ConfigVersion, ApprovalRequest
class ConfigSettingSerializer(serializers.ModelSerializer):
    class Meta: model = ConfigSetting; fields = "__all__"
class ConfigVersionSerializer(serializers.ModelSerializer):
    class Meta: model = ConfigVersion; fields = "__all__"
class ApprovalRequestSerializer(serializers.ModelSerializer):
    class Meta: model = ApprovalRequest; fields = "__all__"
