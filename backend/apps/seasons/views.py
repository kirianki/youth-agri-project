from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .models import Season, Crop, SeasonCrop, GrowthStage, CropCalendarEntry
from .serializers import SeasonSerializer, CropSerializer, SeasonCropSerializer, GrowthStageSerializer, CropCalendarEntrySerializer
from .services import expand_season_crop_calendar
class SeasonViewSet(ScopedModelViewSet):
    queryset = Season.objects.filter(is_deleted=False); serializer_class = SeasonSerializer
    search_fields = ["name"]
    ALLOWED_TRANSITIONS = {"planned": {"active", "closed"}, "active": {"closed"}, "closed": set()}
class CropViewSet(ScopedModelViewSet):
    queryset = Crop.objects.filter(is_deleted=False); serializer_class = CropSerializer
    search_fields = ["name", "code"]
class SeasonCropViewSet(ScopedModelViewSet):
    queryset = SeasonCrop.objects.filter(is_deleted=False); serializer_class = SeasonCropSerializer
    search_fields = ["season__name", "crop__name"]

    @action(detail=True, methods=["post"])
    def expand_calendar(self, request, pk=None):
        obj = self.get_object()
        planting_date = None
        raw = (request.data or {}).get("planting_date")
        if raw:
            try:
                from datetime import date as _date
                planting_date = _date.fromisoformat(str(raw))
            except ValueError:
                return Response(error_payload("validation_error", "planting_date must be YYYY-MM-DD."),
                                status=status.HTTP_400_BAD_REQUEST)
        try:
            result = expand_season_crop_calendar(obj, planting_date=planting_date)
        except ValueError as exc:
            return Response(error_payload("validation_error", str(exc)), status=status.HTTP_400_BAD_REQUEST)
        return Response(result)
class GrowthStageViewSet(ScopedModelViewSet):
    queryset = GrowthStage.objects.filter(is_deleted=False); serializer_class = GrowthStageSerializer
    search_fields = ["name"]
    scope_region_field = ""  # growth stages belong to a crop, not a region
    def get_queryset(self):
        # Unscoped reference data: GrowthStage has no region path, so the
        # base class leaves it visible to any authenticated staff member.
        return super().get_queryset()
class CropCalendarEntryViewSet(ScopedModelViewSet):
    queryset = CropCalendarEntry.objects.filter(is_deleted=False); serializer_class = CropCalendarEntrySerializer
    search_fields = ["guidance_text_en"]
