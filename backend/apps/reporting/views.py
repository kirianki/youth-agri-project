from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.services import InvalidTransition
from apps.core.views import ScopedModelViewSet
from .models import Indicator, ReportDraft
from .serializers import IndicatorSerializer, ReportDraftSerializer


class IndicatorViewSet(ScopedModelViewSet):
    queryset = Indicator.objects.filter(is_deleted=False)
    serializer_class = IndicatorSerializer
from .services import generate_report_draft, send_report, sign_off_report


class ReportDraftViewSet(ScopedModelViewSet):
    queryset = ReportDraft.objects.filter(is_deleted=False)
    serializer_class = ReportDraftSerializer

    def perform_create(self, serializer):
        serializer.save(prepared_by=self.request.user)

    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        """Compute + lock figures, then draft narrative (AI, narrative-only)."""
        region = None
        if request.data.get("region"):
            from apps.geography.models import Region
            region = Region.objects.filter(pk=request.data["region"]).first()
        draft = generate_report_draft(
            report_type=request.data.get("report_type", "management"),
            period_start=request.data["period_start"],
            period_end=request.data["period_end"],
            region=region,
            prepared_by=request.user,
        )
        return Response(self.get_serializer(draft).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="sign-off")
    def sign_off(self, request, pk=None):
        draft = self.get_object()
        try:
            draft = sign_off_report(draft, request.user)
        except InvalidTransition as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(draft).data)

    @action(detail=True, methods=["post"], url_path="send")
    def send(self, request, pk=None):
        draft = self.get_object()
        try:
            draft = send_report(draft, request.user)
        except InvalidTransition as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(draft).data)
