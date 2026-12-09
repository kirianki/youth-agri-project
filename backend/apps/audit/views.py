from rest_framework import status
from rest_framework.response import Response
from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .models import AuditLog, Document
from .serializers import AuditLogSerializer, DocumentSerializer


class AuditLogViewSet(ScopedModelViewSet):
    """Read-only: audit rows are append-only, never created/updated/deleted
    through the API (POST/PUT/PATCH/DELETE return 405)."""
    queryset = AuditLog.objects.all(); serializer_class = AuditLogSerializer
    http_method_names = ["get", "head", "options"]
    search_fields = ["action", "entity_type", "entity_id"]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        for param in ("entity_type", "entity_id", "action"):
            value = params.get(param)
            if value:
                qs = qs.filter(**{param: value})
        return qs


class DocumentViewSet(ScopedModelViewSet):
    """Create/list/detail only: documents are versioned and supersede."""
    queryset = Document.objects.all(); serializer_class = DocumentSerializer
    http_method_names = ["get", "post", "head", "options"]
    search_fields = ["title", "category"]

    def perform_create(self, serializer):
        kwargs = {"uploaded_by": self.request.user}
        supersedes = serializer.validated_data.get("supersedes")
        if supersedes is not None and not serializer.validated_data.get("version_no"):
            kwargs["version_no"] = supersedes.version_no + 1
        serializer.save(**kwargs)

    def destroy(self, request, *args, **kwargs):
        return Response(error_payload("method_not_allowed", "Documents cannot be deleted."),
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)
