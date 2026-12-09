from rest_framework import serializers
from .models import StaffUser, YouthCredential
class StaffUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffUser; fields = ("id", "email", "username", "first_name", "last_name", "phone_e164", "job_title", "is_active")
class YouthCredentialSerializer(serializers.ModelSerializer):
    class Meta:
        model = YouthCredential; fields = ("id", "username", "owner_type", "youth", "group", "status")
