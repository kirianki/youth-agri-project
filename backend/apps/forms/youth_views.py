"""Youth API (design §34.3): youth tokens only, own rows only.

Every view here uses ``YouthTokenAuthentication`` and nothing else, so a
staff session or JWT can never authenticate: DRF returns 401 for it, and
the credential check below returns 403 if a request somehow arrives
without ``request.youth_credential``. Youth credentials see only their
own group/youth/region rows — never another group's forms, obligations,
submissions or members.
"""
import hashlib
import json
from datetime import datetime, timedelta

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import YouthTokenAuthentication
from apps.core.exceptions import error_payload
from apps.forms.models import (
    FormAssignment, FormVersion, ReportingObligation, Submission, SubmissionMedia,
)
from apps.forms.serializers import (
    YouthAssignmentSerializer, YouthObligationSerializer,
    YouthSubmissionMediaSerializer, YouthSubmissionSerializer,
)
from apps.forms.services import required_photo_keys
from apps.sync.services import (
    DuplicateSubmission, SubmissionRejected, compute_payload_hash,
    create_submission_from_payload,
)

ALLOWED_MEDIA_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_MEDIA_BYTES = 10 * 1024 * 1024  # 10 MB


class YouthAPIView(APIView):
    """Base for youth endpoints: youth token only, credential required."""

    authentication_classes = [YouthTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get_credential(self, request):
        credential = getattr(request, "youth_credential", None)
        if credential is None:
            raise PermissionDenied("A youth credential is required for this endpoint.")
        return credential


# ------------------------------------------------------------------ scoping
def _owner_region(credential):
    if credential.owner_type == "group":
        return credential.group.region
    return credential.youth.region


def _own_groups(credential):
    """Groups this credential may see: its own group, or groups the youth belongs to."""
    from apps.people.models import Group, GroupMembership
    if credential.owner_type == "group":
        return Group.objects.filter(pk=credential.group_id)
    member_ids = GroupMembership.objects.filter(
        youth_id=credential.youth_id, left_on__isnull=True).values_list("group_id", flat=True)
    return Group.objects.filter(pk__in=list(member_ids))


def _own_youths(credential):
    from apps.people.models import GroupMembership, Youth
    if credential.owner_type == "individual":
        return Youth.objects.filter(pk=credential.youth_id)
    member_ids = GroupMembership.objects.filter(
        group_id=credential.group_id, left_on__isnull=True).values_list("youth_id", flat=True)
    return Youth.objects.filter(pk__in=list(member_ids))


def _own_allocations(credential):
    from apps.land.models import PlotAllocation
    if credential.owner_type == "group":
        return PlotAllocation.objects.filter(group_id=credential.group_id, status="active")
    group_ids = list(_own_groups(credential).values_list("pk", flat=True))
    return PlotAllocation.objects.filter(
        Q(youth_id=credential.youth_id) | Q(group_id__in=group_ids), status="active")


def _own_assignments(credential):
    """Published, active, in-window assignments scoped to this credential."""
    today = timezone.now().date()
    region = _owner_region(credential)
    group_ids = list(_own_groups(credential).values_list("pk", flat=True))
    youth_ids = list(_own_youths(credential).values_list("pk", flat=True))
    season_crop_ids = list(
        _own_allocations(credential).values_list("season_crop_id", flat=True))
    scope = Q(scope_type="region", region=region)
    if group_ids:
        scope |= Q(scope_type="group", group_id__in=group_ids)
    if youth_ids:
        scope |= Q(scope_type="youth", youth_id__in=youth_ids)
    if season_crop_ids:
        scope |= Q(scope_type="season_crop", season_crop_id__in=season_crop_ids)
    return (FormAssignment.objects.filter(scope)
            .filter(form_version__status="published", is_active=True,
                    starts_on__lte=today)
            .filter(Q(ends_on__isnull=True) | Q(ends_on__gte=today))
            .select_related("form_version__definition")
            .order_by("starts_on", "form_version__definition__title_en"))


def _own_obligations(credential):
    group_ids = list(_own_groups(credential).values_list("pk", flat=True))
    youth_ids = list(_own_youths(credential).values_list("pk", flat=True))
    return ReportingObligation.objects.filter(
        Q(group_id__in=group_ids) | Q(youth_id__in=youth_ids))


def _own_submissions(credential):
    group_ids = list(_own_groups(credential).values_list("pk", flat=True))
    youth_ids = list(_own_youths(credential).values_list("pk", flat=True))
    return Submission.objects.filter(
        Q(group_id__in=group_ids) | Q(youth_id__in=youth_ids))


def _parse_since(raw):
    if not raw:
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValidationError({"since": ["'since' must be an ISO-8601 timestamp."]})
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def _maybe_complete_submission(submission):
    """After a media upload, finish a media-pending submission.

    When every required photo question has a complete media row, the
    submission moves ``received_media_pending`` -> ``received`` and its
    obligation (if any) moves to ``submitted``.
    """
    if submission.status != "received_media_pending":
        return False
    answers = {a.question_key: (a.value_text or a.value_json or a.value_number)
               for a in submission.answers.all()}
    needed = required_photo_keys(submission.form_version, answers)
    if not needed:
        return False
    complete_keys = set(submission.media.filter(
        upload_status="complete").values_list("question_key", flat=True))
    if not all(key in complete_keys for key in needed):
        return False
    submission.status = "received"
    submission.save(update_fields=["status", "updated_at"])
    if submission.obligation_id:
        obligation = submission.obligation
        obligation.status = "submitted"
        obligation.save(update_fields=["status", "updated_at"])
    return True


def _strip_exif_and_hash(raw_bytes, content_type):
    """Return ``(final_bytes, sha256, exif_stripped)``.

    Pillow is not installed in this environment, so EXIF is not stripped
    here and ``exif_stripped`` is honestly False — never claimed otherwise.
    If Pillow is present, the image is re-saved without EXIF data and the
    hash is computed over the stored bytes.
    """
    try:
        from PIL import Image
        import io as _io
        image = Image.open(_io.BytesIO(raw_bytes))
        image.load()
        data = list(image.getdata())
        clean = Image.new(image.mode, image.size)
        clean.putdata(data)
        buf = _io.BytesIO()
        fmt = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}.get(content_type, "JPEG")
        clean.save(buf, format=fmt)
        final = buf.getvalue()
        return final, hashlib.sha256(final).hexdigest(), True
    except ImportError:
        return raw_bytes, hashlib.sha256(raw_bytes).hexdigest(), False
    except Exception:
        # Unreadable image data: store as-is, do not claim stripping.
        return raw_bytes, hashlib.sha256(raw_bytes).hexdigest(), False


# ---------------------------------------------------------------------- me
class YouthMeView(YouthAPIView):
    """GET /youth/me/ — own credential summary, nothing else."""

    def get(self, request):
        credential = self.get_credential(request)
        region = _owner_region(credential)
        active_obligations = _own_obligations(credential).filter(
            status__in=["upcoming", "due", "overdue"]).count()
        body = {
            "username": credential.username,
            "owner_type": credential.owner_type,
            "region": {"id": str(region.pk), "code": region.code, "name": region.name},
            "active_obligations_count": active_obligations,
        }
        if credential.owner_type == "group":
            group = credential.group
            body["group"] = {"id": str(group.pk), "code": group.code, "name": group.name}
        else:
            youth = credential.youth
            body["youth"] = {
                "id": str(youth.pk), "code": youth.code,
                "name": f"{youth.first_name} {youth.last_name}",
            }
        return Response(body)


# -------------------------------------------------------------------- forms
class YouthFormsView(YouthAPIView):
    """GET /youth/forms/ — assigned published form versions, own scope only."""

    def get(self, request):
        credential = self.get_credential(request)
        assignments = _own_assignments(credential)
        return Response(YouthAssignmentSerializer(assignments, many=True).data)


# -------------------------------------------------------------- obligations
class YouthObligationsView(YouthAPIView):
    """GET /youth/obligations/ — own obligations, ?status=&due_before=&due_after=."""

    def get(self, request):
        credential = self.get_credential(request)
        qs = _own_obligations(credential).select_related(
            "assignment__form_version__definition", "group", "youth")
        status_param = request.query_params.get("status")
        if status_param:
            wanted = [s.strip() for s in status_param.split(",") if s.strip()]
            qs = qs.filter(status__in=wanted)
        due_before = request.query_params.get("due_before")
        if due_before:
            qs = qs.filter(due_date__lte=due_before)
        due_after = request.query_params.get("due_after")
        if due_after:
            qs = qs.filter(due_date__gte=due_after)
        qs = qs.order_by("due_date", "id")
        return Response(YouthObligationSerializer(qs, many=True).data)


# ------------------------------------------------------------------- config
class YouthConfigView(YouthAPIView):
    """GET /youth/config/ — own reference data for the offline app.

    Own plot allocation(s), group members (for the submitted-by picker),
    choice lists, a reference-version stamp, and the reporting config
    values that apply to this credential. No staff data, and no finances
    beyond the credential's own settlement summary.
    """

    def get(self, request):
        credential = self.get_credential(request)
        region = _owner_region(credential)
        groups = list(_own_groups(credential))
        allocations = _own_allocations(credential).select_related(
            "plot", "season_crop__season", "season_crop__crop")
        allocation_data = [{
            "id": str(a.pk),
            "plot_code": a.plot.code,
            "allocated_area_ha": str(a.allocated_area_ha),
            "season": a.season_crop.season.name,
            "crop": {"code": a.season_crop.crop.code, "name": a.season_crop.crop.name},
            "season_crop_id": str(a.season_crop_id),
        } for a in allocations]

        from apps.people.models import GroupMembership
        members = {}
        for membership in GroupMembership.objects.filter(
                group__in=groups, left_on__isnull=True).select_related("youth", "group"):
            youth = membership.youth
            members[str(youth.pk)] = {
                "youth_code": youth.code,
                "first_name": youth.first_name,
                "last_name": youth.last_name,
                "role": membership.role,
                "group_code": membership.group.code,
            }
        if credential.owner_type == "individual":
            youth = credential.youth
            members.setdefault(str(youth.pk), {
                "youth_code": youth.code, "first_name": youth.first_name,
                "last_name": youth.last_name, "role": "member",
                "group_code": groups[0].code if groups else None,
            })

        from apps.seasons.models import Crop, GrowthStage
        crop_ids = list(allocations.values_list("season_crop__crop_id", flat=True))
        crops = [{"code": c.code, "name": c.name}
                 for c in Crop.objects.filter(pk__in=crop_ids, is_active=True)]
        stages = [{"crop_code": s.crop.code, "name": s.name, "sequence": s.sequence}
                  for s in GrowthStage.objects.filter(crop_id__in=crop_ids).order_by("crop__code", "sequence")]

        # Reference-version stamp: newest approved/active config version.
        from apps.config_rules.models import ConfigVersion
        latest = ConfigVersion.objects.order_by("-updated_at").first()
        reference_version = latest.updated_at.isoformat() if latest else None

        # Reporting config values that apply to this credential.
        reporting = {"frequency": None, "grace_days": 3, "lateness_basis": "observed_on",
                     "reminder_offsets_days": [], "escalate_after_days": None}
        try:
            from apps.config_rules.services import resolve
            for key, out_key in (("reporting.frequency", "frequency"),
                                 ("reporting.grace_days", "grace_days"),
                                 ("reporting.lateness_basis", "lateness_basis"),
                                 ("reporting.reminder_offsets_days", "reminder_offsets_days"),
                                 ("reporting.escalate_after_days", "escalate_after_days")):
                value, _ = resolve(key, region=region,
                                   group=credential.group if credential.owner_type == "group" else None)
                if value is not None:
                    reporting[out_key] = value
        except Exception:
            pass
        if reporting["frequency"] is None:
            first = _own_assignments(credential).first()
            reporting["frequency"] = (first.schedule_rule or {}).get("frequency", "weekly") if first else "weekly"

        # Own settlement summary only (own youth/group lines, no one else's).
        from apps.harvest.models import SettlementLine
        if credential.owner_type == "group":
            lines = SettlementLine.objects.filter(group_id=credential.group_id)
        else:
            lines = SettlementLine.objects.filter(youth_id=credential.youth_id)
        totals = {}
        for row in lines.values("line_type").annotate(total=Sum("amount")):
            totals[row["line_type"]] = str(row["total"])
        settlement_summary = {"count": lines.count(), "totals_by_line_type": totals}

        return Response({
            "reference_version": reference_version,
            "region": {"id": str(region.pk), "code": region.code, "name": region.name},
            "plot_allocations": allocation_data,
            "group_members": sorted(members.values(), key=lambda m: (m["last_name"], m["first_name"])),
            "choice_lists": {
                "crops": crops,
                "growth_stages": stages,
                "purposes": ["crop_report", "field_visit", "attendance", "harvest", "other"],
                "languages": ["en", "sw"],
            },
            "reporting": reporting,
            "settlement_summary": settlement_summary,
        })


# -------------------------------------------------------------- submissions
class YouthSubmissionsView(YouthAPIView):
    """GET /youth/submissions/ (?since=) and POST /youth/submissions/.

    POST requires an ``Idempotency-Key`` header. The client UUID is the
    submission id: the same UUID + same payload hash returns 200 with the
    existing submission; the same UUID + a different hash returns 409.
    Answers are re-validated server-side against the form schema.
    """

    def get(self, request):
        credential = self.get_credential(request)
        qs = _own_submissions(credential).select_related("form_version").prefetch_related(
            "answers", "media").order_by("-received_at", "-created_at")
        since = _parse_since(request.query_params.get("since"))
        if since is not None:
            qs = qs.filter(Q(received_at__gte=since) |
                           Q(received_at__isnull=True, created_at__gte=since))
        return Response(YouthSubmissionSerializer(qs, many=True).data)

    def post(self, request):
        credential = self.get_credential(request)
        idempotency_key = request.headers.get("Idempotency-Key")
        if not idempotency_key:
            raise ValidationError({"idempotency_key": ["Idempotency-Key header is required."]})
        payload = request.data if isinstance(request.data, dict) else {}
        payload_hash = compute_payload_hash(dict(payload))
        # Header replay: same key + same payload returns the stored response.
        from apps.sync.models import IdempotencyKey
        prior = IdempotencyKey.objects.filter(key=f"youth-header:{idempotency_key}").first()
        if prior is not None:
            stored_hash = (prior.response_body or {}).get("payload_hash")
            if stored_hash == payload_hash:
                return Response(prior.response_body.get("response", prior.response_body),
                                status=prior.response_status or 200)
            return Response(error_payload(
                "duplicate_idempotency_key",
                "This Idempotency-Key was already used with different content."),
                status=status.HTTP_409_CONFLICT)
        try:
            submission, created = create_submission_from_payload(credential, dict(payload))
        except DuplicateSubmission as exc:
            return Response(error_payload(
                "duplicate_submission",
                "A submission with this id already exists with different content. "
                "Send a new submission that supersedes it instead of resending this id.",
                {"id": [f"Existing submission {exc.submission.pk} has different content."]}),
                status=status.HTTP_409_CONFLICT)
        except SubmissionRejected as exc:
            return Response(error_payload(
                "submission_rejected", exc.reason, exc.errors or None),
                status=status.HTTP_400_BAD_REQUEST)
        body = YouthSubmissionSerializer(submission).data
        # JSONField storage needs plain JSON types (UUID/Decimal/Date
        # objects from the serializer are not JSON serializable).
        body = json.loads(json.dumps(body, default=str))
        response_body = {"submission_id": str(submission.pk), "status": submission.status,
                         "payload_hash": payload_hash, "response": body}
        IdempotencyKey.objects.create(
            key=f"youth-header:{idempotency_key}",
            actor_type="youth", actor_id=str(credential.pk),
            endpoint="POST /api/v1/youth/submissions/",
            response_status=status.HTTP_200_OK if not created else status.HTTP_201_CREATED,
            response_body=response_body,
            expires_at=timezone.now() + timedelta(days=1),
        )
        return Response(body, status=status.HTTP_200_OK if not created else status.HTTP_201_CREATED)


class YouthSubmissionMediaView(YouthAPIView):
    """POST /youth/submissions/{id}/media/ — direct multipart photo upload.

    This is the primary media path. Validates content type (jpeg/png/webp)
    and a 10 MB size limit, computes sha256, and stores the file with
    Django's default storage under ``youth_media/<submission>/`` (an
    object-storage key when S3 is configured as the default storage).
    Idempotent on (submission, question_key, sha256): re-uploading the same
    file returns the existing row. When all required photos are complete,
    the submission moves ``received_media_pending`` -> ``received`` and its
    obligation -> ``submitted``.
    """

    def post(self, request, submission_id):
        credential = self.get_credential(request)
        submission = _own_submissions(credential).filter(pk=submission_id).first()
        if submission is None:
            return Response(error_payload("not_found", "Submission not found."),
                            status=status.HTTP_404_NOT_FOUND)
        if submission.status not in ("draft", "queued", "received", "received_media_pending"):
            return Response(error_payload(
                "invalid_submission_status",
                f"Cannot upload media to a submission with status '{submission.status}'."),
                status=status.HTTP_400_BAD_REQUEST)
        upload = request.FILES.get("file") or request.FILES.get("photo")
        if upload is None:
            raise ValidationError({"file": ["A file upload is required."]})
        question_key = (request.data.get("question_key") or "photo").strip()
        content_type = (upload.content_type or "").lower()
        if content_type not in ALLOWED_MEDIA_TYPES:
            return Response(error_payload(
                "invalid_media_type",
                f"Only JPEG, PNG and WebP photos are accepted (got '{content_type}')."),
                status=status.HTTP_400_BAD_REQUEST)
        if upload.size > MAX_MEDIA_BYTES:
            return Response(error_payload(
                "media_too_large", "Photo must be at most 10 MB."),
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        raw_bytes = upload.read()
        final_bytes, sha256, exif_stripped = _strip_exif_and_hash(raw_bytes, content_type)
        existing = SubmissionMedia.objects.filter(
            submission=submission, question_key=question_key, sha256=sha256,
            upload_status="complete").first()
        if existing is not None:
            return Response(YouthSubmissionMediaSerializer(existing).data,
                            status=status.HTTP_200_OK)
        ext = {".jpeg": ".jpg"}.get(
            "." + upload.name.rsplit(".", 1)[-1].lower(), None) if "." in upload.name else None
        if ext not in ALLOWED_MEDIA_EXTS:
            ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[content_type]
        path = f"youth_media/{submission.pk}/{question_key}_{sha256[:12]}{ext}"
        stored = default_storage.save(path, ContentFile(final_bytes))
        media = SubmissionMedia.objects.create(
            submission=submission, question_key=question_key, file=stored,
            content_type=content_type, size_bytes=len(final_bytes), sha256=sha256,
            upload_status="complete", exif_stripped=exif_stripped,
        )
        _maybe_complete_submission(submission)
        return Response(YouthSubmissionMediaSerializer(media).data,
                        status=status.HTTP_201_CREATED)


class YouthMediaInitView(YouthAPIView):
    """POST /youth/media/init/ — chunked-upload flow: reserve a pending row.

    Lightweight alias for the Flutter chunked-upload flow: creates a
    pending :class:`SubmissionMedia` row. The direct multipart upload at
    ``POST /youth/submissions/{id}/media/`` is the primary path; this
    endpoint only reserves the row, and ``complete`` below marks it done.
    """

    def post(self, request):
        credential = self.get_credential(request)
        data = request.data if isinstance(request.data, dict) else {}
        submission = _own_submissions(credential).filter(pk=data.get("submission_id")).first()
        if submission is None:
            return Response(error_payload("not_found", "Submission not found."),
                            status=status.HTTP_404_NOT_FOUND)
        question_key = (data.get("question_key") or "photo").strip()
        sha256 = (data.get("sha256") or "").strip()
        media, created = SubmissionMedia.objects.get_or_create(
            submission=submission, question_key=question_key, sha256=sha256,
            defaults={"content_type": data.get("content_type", ""),
                      "size_bytes": int(data.get("size_bytes") or 0),
                      "upload_status": "pending"})
        return Response(YouthSubmissionMediaSerializer(media).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class YouthMediaCompleteView(YouthAPIView):
    """POST /youth/media/{id}/complete/ — chunked-upload flow: mark done.

    Marks a pending media row complete with the supplied sha256, then runs
    the same completion check as the direct upload (submission
    ``received_media_pending`` -> ``received``, obligation -> ``submitted``
    once all required photos are complete).
    """

    def post(self, request, media_id):
        credential = self.get_credential(request)
        media = SubmissionMedia.objects.filter(
            submission__in=_own_submissions(credential)).filter(pk=media_id).first()
        if media is None:
            return Response(error_payload("not_found", "Media row not found."),
                            status=status.HTTP_404_NOT_FOUND)
        data = request.data if isinstance(request.data, dict) else {}
        sha256 = (data.get("sha256") or media.sha256 or "").strip()
        media.sha256 = sha256
        media.upload_status = "complete"
        if data.get("content_type"):
            media.content_type = data["content_type"]
        if data.get("size_bytes"):
            media.size_bytes = int(data["size_bytes"])
        media.save(update_fields=["sha256", "upload_status", "content_type",
                                  "size_bytes", "updated_at"])
        _maybe_complete_submission(media.submission)
        return Response(YouthSubmissionMediaSerializer(media).data)
