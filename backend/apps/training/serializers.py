from rest_framework import serializers
from .models import ConsultationEvent, TrainingEvent, Attendance, Assessment
class ConsultationEventSerializer(serializers.ModelSerializer):
    class Meta: model = ConsultationEvent; fields = "__all__"
class TrainingEventSerializer(serializers.ModelSerializer):
    class Meta: model = TrainingEvent; fields = "__all__"
class AttendanceSerializer(serializers.ModelSerializer):
    class Meta: model = Attendance; fields = "__all__"
class AssessmentSerializer(serializers.ModelSerializer):
    class Meta: model = Assessment; fields = "__all__"
