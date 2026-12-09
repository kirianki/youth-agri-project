from rest_framework import serializers

from .models import MessageTemplate, Notification


class MessageTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate
        fields = ("id", "key", "channel", "body_en", "body_sw", "variables")


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "template", "recipient_type", "recipient_id", "phone_last4",
                  "channel", "body", "status", "provider_ref", "sent_at",
                  "related_type", "related_id", "created_at")
        read_only_fields = fields
