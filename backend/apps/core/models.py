import uuid
from django.conf import settings
from django.db import models

class BaseModel(models.Model):
    """Section 28.1: every domain model inherits this unless stated."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="%(class)s_created")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="%(class)s_updated")
    version = models.PositiveIntegerField(default=1)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="%(class)s_deleted")

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            self.version = (self.version or 1) + 1
        super().save(*args, **kwargs)

class CodeSequence(models.Model):
    """Per-type row-locked sequence for human codes (28.2), e.g. YTH-000123."""
    prefix = models.CharField(max_length=20, unique=True)
    next_value = models.PositiveIntegerField(default=1)
    class Meta:
        app_label = "core"
    def __str__(self):
        return f"{self.prefix}-{self.next_value}"

class OutboxEvent(models.Model):
    """Transactional outbox (28.5): written in the same txn as the business row."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=100, db_index=True)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    class Meta:
        app_label = "core"
        indexes = [models.Index(fields=["processed_at", "created_at"])]
