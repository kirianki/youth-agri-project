from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.views import ScopedModelViewSet
from .models import ConsultationEvent, TrainingEvent, Attendance, Assessment
from .serializers import (ConsultationEventSerializer, TrainingEventSerializer,
                          AttendanceSerializer, AssessmentSerializer)
from .services import TRAINING_MAP, complete_training
class ConsultationEventViewSet(ScopedModelViewSet):
    queryset = ConsultationEvent.objects.filter(is_deleted=False); serializer_class = ConsultationEventSerializer
    search_fields = ["title", "venue", "summary"]
class TrainingEventViewSet(ScopedModelViewSet):
    queryset = TrainingEvent.objects.filter(is_deleted=False); serializer_class = TrainingEventSerializer
    search_fields = ["title", "cohort_label"]
    ALLOWED_TRANSITIONS = TRAINING_MAP

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        obj = self.get_object()
        return Response(complete_training(obj, request.user))
class AttendanceViewSet(ScopedModelViewSet):
    queryset = Attendance.objects.filter(is_deleted=False); serializer_class = AttendanceSerializer
    # Attendance reaches its region through its event.
    scope_region_field = "event__region"
class AssessmentViewSet(ScopedModelViewSet):
    queryset = Assessment.objects.filter(is_deleted=False); serializer_class = AssessmentSerializer
    # Assessments reach their region through the assessed youth.
    scope_region_field = "youth__region"
