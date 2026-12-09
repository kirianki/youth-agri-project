from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.core.exceptions import error_payload
from apps.core.services import scope_filter
from apps.core.views import ScopedModelViewSet
from apps.geography.models import Region
from .models import Task, CalendarEvent, Milestone, Risk, WorkplanItem, Meeting
from .serializers import (TaskSerializer, CalendarEventSerializer, MilestoneSerializer,
                          RiskSerializer, WorkplanItemSerializer, MeetingSerializer)
from .services import (pm_dashboard, region_dashboard, WORKPLAN_TRANSITIONS,
                       TASK_TRANSITIONS, MILESTONE_TRANSITIONS, RISK_TRANSITIONS)
class WorkplanItemViewSet(ScopedModelViewSet):
    queryset = WorkplanItem.objects.filter(is_deleted=False); serializer_class = WorkplanItemSerializer
    search_fields = ["title"]
    ALLOWED_TRANSITIONS = WORKPLAN_TRANSITIONS
class MeetingViewSet(ScopedModelViewSet):
    queryset = Meeting.objects.filter(is_deleted=False); serializer_class = MeetingSerializer
    search_fields = ["title", "agenda", "minutes"]
class TaskViewSet(ScopedModelViewSet):
    queryset = Task.objects.filter(is_deleted=False); serializer_class = TaskSerializer
    search_fields = ["title", "description"]
    ALLOWED_TRANSITIONS = TASK_TRANSITIONS
class CalendarEventViewSet(ScopedModelViewSet):
    queryset = CalendarEvent.objects.filter(is_deleted=False); serializer_class = CalendarEventSerializer
    search_fields = ["title"]
    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("from"):
            qs = qs.filter(starts_at__date__gte=params["from"])
        if params.get("to"):
            qs = qs.filter(starts_at__date__lte=params["to"])
        if params.get("type"):
            qs = qs.filter(event_type=params["type"])
        return qs
class MilestoneViewSet(ScopedModelViewSet):
    queryset = Milestone.objects.filter(is_deleted=False); serializer_class = MilestoneSerializer
    search_fields = ["title"]
    ALLOWED_TRANSITIONS = MILESTONE_TRANSITIONS
class RiskViewSet(ScopedModelViewSet):
    queryset = Risk.objects.filter(is_deleted=False); serializer_class = RiskSerializer
    search_fields = ["title", "category"]
    ALLOWED_TRANSITIONS = RISK_TRANSITIONS
@extend_schema(responses={"200": {"type": "object"}})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_pm(request):
    return Response(pm_dashboard(user=request.user))
@extend_schema(responses={"200": {"type": "object"}})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_region(request, region_id):
    region = get_object_or_404(Region, pk=region_id)
    if not request.user.is_superuser:
        # Region has no `region` FK of its own: check the assignment directly.
        if not request.user.assigned_regions.filter(region_id=region.id).exists():
            return Response(error_payload("not_found", "Region not found."), status=404)
    return Response(region_dashboard(region, user=request.user))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def calendar_export_ics(request):
    """GET /staff/calendar/export.ics — text/calendar built from CalendarEvent rows."""
    qs = scope_filter(CalendarEvent.objects.filter(is_deleted=False), request.user)
    params = request.query_params
    if params.get("from"):
        qs = qs.filter(starts_at__date__gte=params["from"])
    if params.get("to"):
        qs = qs.filter(starts_at__date__lte=params["to"])
    if params.get("region"):
        qs = qs.filter(region_id=params["region"])
    if params.get("type"):
        qs = qs.filter(event_type=params["type"])
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Three Twelve//Youth Agriculture//EN",
             "CALSCALE:GREGORIAN"]
    def _fmt(dt):
        return timezone.localtime(dt).strftime("%Y%m%dT%H%M%S") if dt else ""
    for ev in qs.order_by("starts_at"):
        uid = f"{ev.id}@youth-agri"
        lines += ["BEGIN:VEVENT", f"UID:{uid}",
                  f"DTSTAMP:{_fmt(ev.created_at) or _fmt(ev.starts_at)}",
                  f"DTSTART:{_fmt(ev.starts_at)}", f"DTEND:{_fmt(ev.ends_at)}",
                  f"SUMMARY:{ev.title}", f"DESCRIPTION:{ev.event_type}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    body = "\r\n".join(lines) + "\r\n"
    response = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="calendar.ics"'
    return response
