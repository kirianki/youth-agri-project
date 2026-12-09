from django.contrib import admin
from .models import CodeSequence, OutboxEvent
@admin.register(CodeSequence)
class CodeSequenceAdmin(admin.ModelAdmin):
    list_display = ("prefix", "next_value")
@admin.register(OutboxEvent)
class OutboxEventAdmin(admin.ModelAdmin):
    list_display = ("event_type", "aggregate_type", "aggregate_id", "processed_at", "attempts")
    list_filter = ("event_type",)
