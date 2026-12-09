from datetime import date, timedelta

from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.exceptions import error_payload
from apps.core.services import transition as core_transition
from apps.core.views import ScopedModelViewSet
from .models import (FormDefinition, FormVersion, FormAssignment, ReportingObligation,
                     Submission, SubmissionAnswer, SubmissionMedia)
from .serializers import (FormDefinitionSerializer, FormVersionSerializer, FormAssignmentSerializer,
                          ReportingObligationSerializer, SubmissionSerializer,
                          SubmissionAnswerSerializer, SubmissionMediaSerializer)
from .services import generate_obligations_for_assignment

SUBMISSION_MAP = {
    "draft": {"queued", "superseded"},
    "queued": {"received", "superseded"},
    "received": {"accepted", "queried", "received_media_pending", "superseded"},
    "received_media_pending": {"received", "accepted", "queried", "superseded"},
    "accepted": {"queried", "superseded"},
    "queried": {"received", "accepted", "superseded"},
    "superseded": set(),
}
OBLIGATION_MAP = {
    "upcoming": {"due", "submitted", "waived"},
    "due": {"overdue", "submitted", "waived"},
    "overdue": {"submitted", "waived"},
    "submitted": {"accepted", "waived"},
    "accepted": set(),
    "waived": set(),
}
FORM_VERSION_MAP = {
    "draft": {"published", "retired"},
    "published": {"retired"},
    "retired": set(),
}


class FormDefinitionViewSet(ScopedModelViewSet):
    queryset = FormDefinition.objects.filter(is_deleted=False); serializer_class = FormDefinitionSerializer
    search_fields = ["slug", "title_en"]
    scope_region_field = ""


class FormVersionViewSet(ScopedModelViewSet):
    queryset = FormVersion.objects.filter(is_deleted=False); serializer_class = FormVersionSerializer
    ALLOWED_TRANSITIONS = FORM_VERSION_MAP
    scope_region_field = ""


class FormAssignmentViewSet(ScopedModelViewSet):
    queryset = FormAssignment.objects.filter(is_deleted=False); serializer_class = FormAssignmentSerializer


class ReportingObligationViewSet(ScopedModelViewSet):
    queryset = ReportingObligation.objects.filter(is_deleted=False); serializer_class = ReportingObligationSerializer
    ALLOWED_TRANSITIONS = OBLIGATION_MAP

    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        data = request.data or {}
        assignment = get_object_or_404(FormAssignment, pk=data.get("assignment_id")) if data.get("assignment_id") else None
        if assignment is None:
            return Response(error_payload("validation_error", "`assignment_id` is required."),
                            status=status.HTTP_400_BAD_REQUEST)
        horizon_days = int(data.get("horizon_days", 60))
        start = max(date.today(), assignment.starts_on)
        end = start + timedelta(days=horizon_days)
        rule = assignment.schedule_rule or {}
        frequency = str(rule.get("frequency", "weekly")).lower()
        grace_days = int(rule.get("grace_days", 3))
        step = {"daily": 1, "weekly": 7, "fortnightly": 14, "monthly": 30}.get(frequency, 7)
        # Owners depend on the assignment scope.
        owners_base = []
        if assignment.scope_type == "group" and assignment.group is not None:
            owners_base.append({"group": assignment.group, "region": assignment.region or assignment.group.region})
        elif assignment.scope_type == "youth" and assignment.youth is not None:
            owners_base.append({"youth": assignment.youth, "region": assignment.region or assignment.youth.region})
        elif assignment.scope_type == "season_crop" and assignment.season_crop is not None:
            from apps.land.models import PlotAllocation
            allocs = PlotAllocation.objects.filter(season_crop=assignment.season_crop, status="active")
            for alloc in allocs:
                owners_base.append({"group": alloc.group, "youth": alloc.youth,
                                    "plot_allocation": alloc, "season_crop": assignment.season_crop,
                                    "region": alloc.region})
        else:  # region scope (or fallback): every group in the region.
            from apps.people.models import Group
            region = assignment.region
            if region is None:
                return Response(error_payload("validation_error", "Assignment has no region to expand."),
                                status=status.HTTP_400_BAD_REQUEST)
            for group in Group.objects.filter(region=region, is_deleted=False):
                owners_base.append({"group": group, "region": region})
        owners = []
        due = start
        while due <= end:
            for base in owners_base:
                owners.append({**base, "due_date": due, "grace_days": grace_days,
                               "season_crop": base.get("season_crop") or assignment.season_crop})
            due += timedelta(days=step)
        created = generate_obligations_for_assignment(assignment, owners)
        return Response({"assignment_id": str(assignment.id), "created": created,
                         "owners": len(owners_base), "horizon_days": horizon_days})

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        group_by = request.query_params.get("group_by", "region")
        qs = self.get_queryset()
        if group_by == "crop":
            rows = (qs.values("season_crop__crop__name", "status")
                    .annotate(count=Count("id")).order_by("season_crop__crop__name", "status"))
            return Response([{"group": r["season_crop__crop__name"], "status": r["status"], "count": r["count"]} for r in rows])
        if group_by == "period":
            rows = (qs.values("due_date", "status")
                    .annotate(count=Count("id")).order_by("due_date", "status"))
            return Response([{"group": str(r["due_date"]), "status": r["status"], "count": r["count"]} for r in rows])
        rows = (qs.values("region__name", "status")
                .annotate(count=Count("id")).order_by("region__name", "status"))
        return Response([{"group": r["region__name"], "status": r["status"], "count": r["count"]} for r in rows])


class SubmissionViewSet(ScopedModelViewSet):
    queryset = Submission.objects.all(); serializer_class = SubmissionSerializer
    search_fields = ["query_message"]
    ALLOWED_TRANSITIONS = SUBMISSION_MAP

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        obj = self.get_object()
        if obj.status not in ("received", "received_media_pending", "queried"):
            return Response(error_payload("invalid_transition", f"Submission is {obj.status}, cannot accept."),
                            status=status.HTTP_409_CONFLICT)
        core_transition(obj, "accepted", SUBMISSION_MAP, actor=request.user)
        obj.reviewed_by = request.user
        obj.reviewed_at = timezone.now()
        obj.save(update_fields=["reviewed_by", "reviewed_at"])
        if obj.obligation is not None and obj.obligation.status == "submitted":
            core_transition(obj.obligation, "accepted", OBLIGATION_MAP, actor=request.user)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def query(self, request, pk=None):
        obj = self.get_object()
        message = (request.data or {}).get("message", "")
        if not message:
            return Response(error_payload("validation_error", "`message` is required."),
                            status=status.HTTP_400_BAD_REQUEST)
        if obj.status not in ("received", "received_media_pending", "accepted"):
            return Response(error_payload("invalid_transition", f"Submission is {obj.status}, cannot query."),
                            status=status.HTTP_409_CONFLICT)
        obj.query_message = message
        obj.save(update_fields=["query_message"])
        core_transition(obj, "queried", SUBMISSION_MAP, actor=request.user)
        obj.reviewed_by = request.user
        obj.reviewed_at = timezone.now()
        obj.save(update_fields=["reviewed_by", "reviewed_at"])
        # The obligation stays "submitted" on query.
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)


class SubmissionAnswerViewSet(ScopedModelViewSet):
    queryset = SubmissionAnswer.objects.filter(is_deleted=False); serializer_class = SubmissionAnswerSerializer
    http_method_names = ["get", "head", "options"]
    scope_region_field = "submission__region"


class SubmissionMediaViewSet(ScopedModelViewSet):
    queryset = SubmissionMedia.objects.filter(is_deleted=False); serializer_class = SubmissionMediaSerializer
    http_method_names = ["get", "head", "options"]
    scope_region_field = "submission__region"
