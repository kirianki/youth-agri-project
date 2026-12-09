from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .models import FieldVisit, Issue, Intervention
from .serializers import FieldVisitSerializer, IssueSerializer, InterventionSerializer
from .services import VISIT_MAP, ISSUE_MAP, escalate_issue, resolve_issue
class FieldVisitViewSet(ScopedModelViewSet):
    queryset = FieldVisit.objects.filter(is_deleted=False); serializer_class = FieldVisitSerializer
    search_fields = ["code", "findings"]
    ALLOWED_TRANSITIONS = VISIT_MAP
class IssueViewSet(ScopedModelViewSet):
    queryset = Issue.objects.filter(is_deleted=False); serializer_class = IssueSerializer
    search_fields = ["description"]
    ALLOWED_TRANSITIONS = ISSUE_MAP

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        obj = self.get_object()
        resolution = (request.data or {}).get("resolution", "")
        if not resolution:
            return Response(error_payload("validation_error", "`resolution` is required."),
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            resolve_issue(obj, request.user, resolution)
        except Exception as exc:
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def escalate(self, request, pk=None):
        obj = self.get_object()
        action_taken = (request.data or {}).get("action_taken", "")
        if not action_taken:
            return Response(error_payload("validation_error", "`action_taken` is required."),
                            status=status.HTTP_400_BAD_REQUEST)
        intervention = escalate_issue(obj, request.user, action_taken,
                                      cost=(request.data or {}).get("cost"),
                                      follow_up_on=(request.data or {}).get("follow_up_on"))
        return Response(InterventionSerializer(intervention).data, status=status.HTTP_201_CREATED)
class InterventionViewSet(ScopedModelViewSet):
    queryset = Intervention.objects.filter(is_deleted=False); serializer_class = InterventionSerializer
    search_fields = ["action_taken"]
    # Interventions reach their region through their issue.
    scope_region_field = "issue__region"
