"""Staff read-only views for templates and notifications.

Not wired into config/urls.py (owned by another agent): include
``apps.messaging.urls`` under the staff router, or register these viewsets
on the staff router, to expose them.
"""
from apps.core.views import ScopedModelViewSet
from .models import MessageTemplate, Notification
from .serializers import MessageTemplateSerializer, NotificationSerializer


class MessageTemplateViewSet(ScopedModelViewSet):
    queryset = MessageTemplate.objects.filter(is_deleted=False)
    serializer_class = MessageTemplateSerializer


class NotificationViewSet(ScopedModelViewSet):
    queryset = Notification.objects.filter(is_deleted=False).order_by("-created_at")
    serializer_class = NotificationSerializer
