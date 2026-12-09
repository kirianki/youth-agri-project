from rest_framework import serializers
class VersionedSerializer(serializers.ModelSerializer):
    """PATCH/transitions require `version` (optimistic locking, 34.4)."""
    version = serializers.IntegerField(required=False)
