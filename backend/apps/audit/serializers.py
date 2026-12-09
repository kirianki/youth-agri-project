from rest_framework import serializers
from .models import AuditLog, Document
class AuditLogSerializer(serializers.ModelSerializer):
    class Meta: model = AuditLog; fields = "__all__"
class DocumentSerializer(serializers.ModelSerializer):
    class Meta: model = Document; fields = "__all__"
