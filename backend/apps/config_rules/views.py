from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from apps.geography.models import Region
from apps.people.models import Group
from apps.seasons.models import SeasonCrop
from .models import ConfigSetting, ConfigVersion, ApprovalRequest
from .serializers import ConfigSettingSerializer, ConfigVersionSerializer, ApprovalRequestSerializer
from .services import ConfigApprovalError, approve_config_version, resolve as config_resolve

CONFIG_VERSION_TRANSITIONS = {
    "draft": {"pending_approval", "approved", "rejected"},
    "pending_approval": {"approved", "rejected"},
    "approved": {"superseded"},
    "superseded": set(),
    "rejected": set(),
}


class ConfigSettingViewSet(ScopedModelViewSet):
    queryset = ConfigSetting.objects.filter(is_deleted=False); serializer_class = ConfigSettingSerializer
    search_fields = ["key", "description"]
    scope_region_field = ""


class ConfigVersionViewSet(ScopedModelViewSet):
    queryset = ConfigVersion.objects.filter(is_deleted=False); serializer_class = ConfigVersionSerializer
    ALLOWED_TRANSITIONS = CONFIG_VERSION_TRANSITIONS
    scope_region_field = ""

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        obj = self.get_object()
        try:
            approve_config_version(obj, request.user)
        except ConfigApprovalError as exc:
            code = "maker_checker" if "Maker-checker" in str(exc) else "invalid_transition"
            return Response(error_payload(code, str(exc)),
                            status=status.HTTP_403_FORBIDDEN if code == "maker_checker" else status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)


class ApprovalRequestViewSet(ScopedModelViewSet):
    queryset = ApprovalRequest.objects.filter(is_deleted=False); serializer_class = ApprovalRequestSerializer
    search_fields = ["subject_type", "action"]
    scope_region_field = ""

    def create(self, request, *args, **kwargs):
        # Approval requests are created by the system/services, never directly.
        return Response(error_payload("method_not_allowed",
                                      "Approval requests cannot be created directly; use the decide action on an existing request."),
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        obj = self.get_object()
        decision = (request.data or {}).get("decision")
        reason = (request.data or {}).get("reason", "")
        if decision not in ("approved", "rejected"):
            return Response(error_payload("validation_error", "`decision` must be approved or rejected."),
                            status=status.HTTP_400_BAD_REQUEST)
        if obj.status != "pending":
            return Response(error_payload("invalid_transition", f"Approval request is {obj.status}, not pending."),
                            status=status.HTTP_409_CONFLICT)
        if obj.requested_by_id == request.user.pk:
            return Response(error_payload("maker_checker",
                                          "Maker-checker: the requester cannot decide their own approval request."),
                            status=status.HTTP_403_FORBIDDEN)
        obj.status = decision
        obj.decided_by = request.user
        from django.utils import timezone
        obj.decided_at = timezone.now()
        obj.decision_reason = reason
        try:
            obj.save(update_fields=["status", "decided_by", "decided_at", "decision_reason", "updated_at", "version"])
        except IntegrityError:
            return Response(error_payload("maker_checker",
                                          "Maker-checker: the requester cannot decide their own approval request."),
                            status=status.HTTP_403_FORBIDDEN)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def config_effective(request):
    """GET /staff/config/effective/?key=&region=&season_crop=&group="""
    key = request.query_params.get("key")
    if not key:
        return Response(error_payload("validation_error", "`key` is required."),
                        status=status.HTTP_400_BAD_REQUEST)
    kwargs = {}
    if request.query_params.get("region"):
        kwargs["region"] = get_object_or_404(Region, pk=request.query_params["region"])
    if request.query_params.get("season_crop"):
        kwargs["season_crop"] = get_object_or_404(SeasonCrop, pk=request.query_params["season_crop"])
    if request.query_params.get("group"):
        kwargs["group"] = get_object_or_404(Group, pk=request.query_params["group"])
    value, provenance = config_resolve(key, **kwargs)
    return Response({"key": key, "value": value, "provenance": provenance})
