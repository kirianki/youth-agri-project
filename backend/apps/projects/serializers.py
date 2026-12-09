from rest_framework import serializers
from .models import Task, CalendarEvent, Milestone, Risk, WorkplanItem, Meeting
class TaskSerializer(serializers.ModelSerializer):
    class Meta: model = Task; fields = "__all__"
class CalendarEventSerializer(serializers.ModelSerializer):
    class Meta: model = CalendarEvent; fields = "__all__"
class MilestoneSerializer(serializers.ModelSerializer):
    class Meta: model = Milestone; fields = "__all__"
class RiskSerializer(serializers.ModelSerializer):
    class Meta: model = Risk; fields = "__all__"
class WorkplanItemSerializer(serializers.ModelSerializer):
    class Meta: model = WorkplanItem; fields = "__all__"
class MeetingSerializer(serializers.ModelSerializer):
    class Meta: model = Meeting; fields = "__all__"
