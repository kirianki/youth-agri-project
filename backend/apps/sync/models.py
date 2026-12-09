import uuid
from django.db import models
class SyncBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device = models.ForeignKey("accounts.Device", on_delete=models.PROTECT, related_name="sync_batches")
    received_at = models.DateTimeField(auto_now_add=True)
    item_count = models.PositiveIntegerField(default=0); accepted_count = models.PositiveIntegerField(default=0); rejected_count = models.PositiveIntegerField(default=0)
    payload_hash = models.CharField(max_length=64, blank=True)
    class Meta: app_label = "sync"
class IdempotencyKey(models.Model):
    key = models.CharField(max_length=200, unique=True)
    actor_type = models.CharField(max_length=20, blank=True); actor_id = models.CharField(max_length=64, blank=True)
    endpoint = models.CharField(max_length=200, blank=True)
    response_status = models.PositiveIntegerField(null=True, blank=True)
    response_body = models.JSONField(default=dict)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: app_label = "sync"
