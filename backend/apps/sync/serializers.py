"""Serializers for the offline sync API (design §35)."""
from rest_framework import serializers

from .models import SyncBatch


class SyncBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncBatch
        fields = ["id", "device", "received_at", "item_count", "accepted_count",
                  "rejected_count", "payload_hash"]


class SyncItemResultSerializer(serializers.Serializer):
    client_id = serializers.CharField(allow_null=True, required=False)
    submission_id = serializers.CharField(allow_null=True, required=False)
    status = serializers.CharField(allow_null=True, required=False)
    late = serializers.BooleanField(required=False)
    reason = serializers.CharField(allow_null=True, required=False)
    errors = serializers.DictField(required=False)


class SyncBatchResultSerializer(serializers.Serializer):
    batch_id = serializers.CharField()
    item_count = serializers.IntegerField()
    accepted_count = serializers.IntegerField()
    rejected_count = serializers.IntegerField()
    payload_hash = serializers.CharField()
    accepted = SyncItemResultSerializer(many=True)
    rejected = SyncItemResultSerializer(many=True)
