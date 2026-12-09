from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .models import Youth, Group, RegisterParty, EligibilityCheck, Consent, GroupMembership
from .serializers import (YouthSerializer, GroupSerializer, RegisterPartySerializer,
                          EligibilityCheckSerializer, ConsentSerializer, GroupMembershipSerializer)
from .services import EligibilityError, add_group_membership, remove_group_membership, run_eligibility
YOUTH_TRANSITIONS = {
    "registered": {"screened", "exited"},
    "screened": {"eligible", "ineligible", "exited"},
    "eligible": {"grouped", "exited"},
    "ineligible": {"screened", "exited"},
    "trained": {"grouped", "exited"},
    "grouped": {"allocated", "exited"},
    "allocated": {"active", "exited"},
    "active": {"harvested", "exited"},
    "harvested": {"settled", "exited"},
    "settled": {"exited"},
    "exited": set(),
}
GROUP_TRANSITIONS = {
    "forming": {"active", "suspended", "closed"},
    "active": {"suspended", "closed"},
    "suspended": {"active", "closed"},
    "closed": set(),
}
class YouthViewSet(ScopedModelViewSet):
    queryset = Youth.objects.filter(is_deleted=False); serializer_class = YouthSerializer
    search_fields = ["first_name", "last_name", "code", "phone_e164", "village", "ward"]
    ALLOWED_TRANSITIONS = YOUTH_TRANSITIONS
class GroupViewSet(ScopedModelViewSet):
    queryset = Group.objects.filter(is_deleted=False); serializer_class = GroupSerializer
    search_fields = ["name", "code"]
    ALLOWED_TRANSITIONS = GROUP_TRANSITIONS
class RegisterPartyViewSet(ScopedModelViewSet):
    queryset = RegisterParty.objects.filter(is_deleted=False); serializer_class = RegisterPartySerializer
    search_fields = ["name", "code", "contact_person"]
class EligibilityCheckViewSet(ScopedModelViewSet):
    queryset = EligibilityCheck.objects.filter(is_deleted=False); serializer_class = EligibilityCheckSerializer
    search_fields = ["criterion_key"]
    scope_region_field = "youth__region"

    @action(detail=False, methods=["post"], url_path="run")
    def run(self, request):
        data = request.data or {}
        from .models import Youth
        try:
            youth = Youth.objects.get(pk=data["youth_id"])
            criteria = data["criteria"]
        except (KeyError, TypeError, ValueError, Youth.DoesNotExist):
            return Response(error_payload("validation_error", "`youth_id` and `criteria` are required."),
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            checks = run_eligibility(youth, criteria, request.user)
        except EligibilityError as exc:
            return Response(error_payload("validation_error", str(exc)), status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(checks, many=True).data, status=status.HTTP_201_CREATED)
class ConsentViewSet(ScopedModelViewSet):
    queryset = Consent.objects.filter(is_deleted=False); serializer_class = ConsentSerializer
    scope_region_field = "youth__region"
class GroupMembershipViewSet(ScopedModelViewSet):
    queryset = GroupMembership.objects.filter(is_deleted=False); serializer_class = GroupMembershipSerializer
    scope_region_field = "group__region"

    def perform_create(self, serializer):
        # Enforce the one-active-membership rule via the service.
        membership = add_group_membership(
            serializer.validated_data["group"], serializer.validated_data["youth"],
            role=serializer.validated_data.get("role", "member"), added_by=self.request.user)
        serializer.instance = membership

    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except EligibilityError as exc:
            return Response(error_payload("validation_error", str(exc)), status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"])
    def remove(self, request, pk=None):
        obj = self.get_object()
        remove_group_membership(obj, removed_by=request.user)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)
