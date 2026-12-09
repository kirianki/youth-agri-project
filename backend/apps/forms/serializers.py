from rest_framework import serializers
from .models import (FormDefinition, FormVersion, FormAssignment, ReportingObligation,
                     Submission, SubmissionAnswer, SubmissionMedia)
class FormDefinitionSerializer(serializers.ModelSerializer):
    class Meta: model = FormDefinition; fields = "__all__"
class FormVersionSerializer(serializers.ModelSerializer):
    class Meta: model = FormVersion; fields = "__all__"
class FormAssignmentSerializer(serializers.ModelSerializer):
    class Meta: model = FormAssignment; fields = "__all__"
class ReportingObligationSerializer(serializers.ModelSerializer):
    class Meta: model = ReportingObligation; fields = "__all__"
class SubmissionSerializer(serializers.ModelSerializer):
    class Meta: model = Submission; fields = "__all__"
class SubmissionAnswerSerializer(serializers.ModelSerializer):
    class Meta: model = SubmissionAnswer; fields = "__all__"
class SubmissionMediaSerializer(serializers.ModelSerializer):
    class Meta: model = SubmissionMedia; fields = "__all__"


# Youth-facing serializers (used by apps/forms/youth_views.py, which is
# owned by the youth-flow work): read shapes for the offline youth app.
# form_slug/form_title are kept for the staff-side readers; the youth app
# also needs the assignment id, schema and schedule_rule inline.
class YouthAssignmentSerializer(serializers.ModelSerializer):
    assignment_id = serializers.UUIDField(source="id", read_only=True)
    form_version_id = serializers.UUIDField(source="form_version.pk", read_only=True)
    form_slug = serializers.CharField(source="form_version.definition.slug", read_only=True)
    definition_slug = serializers.CharField(source="form_version.definition.slug", read_only=True)
    form_title = serializers.CharField(source="form_version.definition.title_en", read_only=True)
    title_en = serializers.CharField(source="form_version.definition.title_en", read_only=True)
    purpose = serializers.CharField(source="form_version.definition.purpose", read_only=True)
    version_no = serializers.IntegerField(source="form_version.version_no", read_only=True)
    schema = serializers.JSONField(source="form_version.schema", read_only=True)

    class Meta:
        model = FormAssignment
        fields = ["id", "assignment_id", "form_version_id", "form_slug", "definition_slug",
                  "form_title", "title_en", "purpose", "version_no", "schema",
                  "form_version", "scope_type", "region", "season_crop", "group",
                  "youth", "schedule_rule", "starts_on", "ends_on", "is_active"]
class YouthObligationSerializer(serializers.ModelSerializer):
    form_title = serializers.CharField(
        source="assignment.form_version.definition.title_en", read_only=True)
    form_version_id = serializers.UUIDField(
        source="assignment.form_version.pk", read_only=True)
    group_code = serializers.CharField(source="group.code", read_only=True)
    youth_code = serializers.CharField(source="youth.code", read_only=True)

    class Meta:
        model = ReportingObligation
        fields = ["id", "assignment", "form_title", "form_version_id", "group",
                  "group_code", "youth", "youth_code", "plot_allocation",
                  "season_crop", "region", "due_date", "grace_until", "status",
                  "submission", "reminder_count"]
class YouthSubmissionAnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubmissionAnswer
        fields = ["question_key", "repeat_index", "value_text", "value_number",
                  "value_date", "value_json"]
class YouthSubmissionMediaSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubmissionMedia
        fields = "__all__"
class YouthSubmissionSerializer(serializers.ModelSerializer):
    answers = YouthSubmissionAnswerSerializer(many=True, read_only=True)
    media = YouthSubmissionMediaSerializer(many=True, read_only=True)
    form_version_id = serializers.UUIDField(source="form_version.pk", read_only=True)

    class Meta:
        model = Submission
        fields = ["id", "form_version", "form_version_id", "obligation", "group",
                  "youth", "plot_allocation", "season_crop", "region", "channel",
                  "status", "observed_on", "device_created_at", "received_at",
                  "query_message", "client_payload_hash", "answers", "media"]
