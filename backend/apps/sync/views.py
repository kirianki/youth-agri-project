"""Offline sync endpoints (design §35).

The youth batch endpoint lives under the youth namespace and uses youth
token auth only. Staff field-mode sync reuses the same service code path
(see ``apps.sync.services.process_staff_sync_batch``) and is exposed to
staff through the staff API, not here.
"""
import uuid

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import YouthTokenAuthentication
from apps.accounts.models import Device
from apps.core.exceptions import error_payload
from .serializers import SyncBatchResultSerializer
from .services import process_sync_batch


class YouthSyncBatchView(APIView):
    """POST /youth/sync/ — submit one offline batch of submissions.

    Body: ``{"device_uuid": "<uuid>", "items": [<submission payload>, ...]}``.
    Every item is validated and either accepted or rejected with a
    plain-language reason; nothing is silently dropped. The response is
    200 with accepted/rejected lists and a recorded ``SyncBatch`` id, even
    when some items are rejected — a rejected item is a per-item outcome,
    not a failed request.
    """

    authentication_classes = [YouthTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        credential = getattr(request, "youth_credential", None)
        if credential is None:
            return Response(error_payload(
                "forbidden", "A youth credential is required for this endpoint."),
                status=status.HTTP_403_FORBIDDEN)
        data = request.data if isinstance(request.data, dict) else {}
        raw_device = data.get("device_uuid")
        if not raw_device:
            raise ValidationError({"device_uuid": ["device_uuid is required."]})
        try:
            device_uuid = uuid.UUID(str(raw_device))
        except ValueError:
            raise ValidationError({"device_uuid": ["device_uuid must be a valid UUID."]})
        device, _ = Device.objects.get_or_create(
            device_uuid=device_uuid, credential=credential)
        items = data.get("items")
        if items is None:
            raise ValidationError({"items": ["items is required."]})
        if not isinstance(items, list):
            raise ValidationError({"items": ["items must be a list."]})
        result = process_sync_batch(credential=credential, device=device, items=items)
        return Response(SyncBatchResultSerializer(result).data)
