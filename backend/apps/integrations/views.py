"""Webhook endpoints (design §40/§41) + staff read-only M-Pesa ledger.

All webhook views return HTTP 200 quickly, even when processing fails:
Daraja retries aggressively on non-2xx, which would double-apply
payments. Processing errors are recorded on the MpesaTransaction row
instead. The optional shared secret ``X-Mpesa-Signature`` is verified
against env MPESA_WEBHOOK_SECRET when it is set; when unset the webhook
is accepted and a warning is logged (dev/sandbox posture).
"""
import json
import logging
import os

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.core.services import scope_filter
from .models import MpesaTransaction
from .serializers import MpesaTransactionSerializer
from .services import DarajaClient, ProviderError

logger = logging.getLogger(__name__)


def _webhook_secret_ok(request):
    secret = os.environ.get("MPESA_WEBHOOK_SECRET") or ""
    if not secret:
        logger.warning("MPESA_WEBHOOK_SECRET unset: accepting webhook without verification")
        return True
    return request.headers.get("X-Mpesa-Signature") == secret


def _parse_json_body(request):
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def _record_processing_error(payload, error):
    """Best-effort: stash the error on the transaction row for manual review."""
    try:
        conv = (payload.get("Result") or payload).get("ConversationID") or ""
        txn = MpesaTransaction.objects.filter(conversation_id=conv).first() if conv else None
        if txn is not None:
            raw = dict(txn.raw_callback or {})
            raw["processing_error"] = str(error)
            raw["processing_error_at"] = timezone.now().isoformat()
            txn.raw_callback = raw
            txn.save(update_fields=["raw_callback"])
    except Exception:  # noqa: BLE001 - error recording must never raise
        logger.exception("Could not record webhook processing error")


@api_view(["POST"])
@permission_classes([AllowAny])
def mpesa_b2c_result(request):
    if not _webhook_secret_ok(request):
        return Response({"ResultCode": 1, "ResultDesc": "Invalid signature"},
                        status=status.HTTP_403_FORBIDDEN)
    payload = _parse_json_body(request)
    try:
        outcome = DarajaClient().process_b2c_result(payload)
    except Exception as exc:  # noqa: BLE001 - always 200 to Daraja
        logger.exception("B2C result processing failed")
        _record_processing_error(payload, exc)
        outcome = {"error": str(exc)}
    return Response({"ResultCode": 0, "ResultDesc": "Accepted", **outcome})


@api_view(["POST"])
@permission_classes([AllowAny])
def mpesa_timeout(request):
    if not _webhook_secret_ok(request):
        return Response({"ResultCode": 1, "ResultDesc": "Invalid signature"},
                        status=status.HTTP_403_FORBIDDEN)
    payload = _parse_json_body(request)
    try:
        outcome = DarajaClient().process_b2c_timeout(payload)
    except Exception as exc:  # noqa: BLE001 - always 200 to Daraja
        logger.exception("B2C timeout processing failed")
        _record_processing_error(payload, exc)
        outcome = {"error": str(exc)}
    return Response({"ResultCode": 0, "ResultDesc": "Accepted", **outcome})


@api_view(["POST"])
@permission_classes([AllowAny])
def sms_delivery(request):
    """Delivery receipt from the SMS provider: update Notification by ref."""
    from apps.messaging.models import Notification

    payload = _parse_json_body(request)
    ref = payload.get("provider_ref") or payload.get("messageId") or payload.get("id") or ""
    status_text = str(payload.get("status") or payload.get("delivery_status") or "").lower()
    if not ref:
        return Response({"ok": False, "error": "missing provider_ref"},
                        status=status.HTTP_400_BAD_REQUEST)
    notification = Notification.objects.filter(provider_ref=ref).first()
    if notification is None:
        return Response({"ok": False, "error": "unknown provider_ref"},
                        status=status.HTTP_404_NOT_FOUND)
    if status_text in ("delivered", "delivery_success", "success"):
        notification.status = "delivered"
    elif status_text in ("failed", "undelivered", "rejected", "error"):
        notification.status = "failed"
    notification.save(update_fields=["status", "updated_at"])
    return Response({"ok": True, "status": notification.status})


@api_view(["POST"])
@permission_classes([AllowAny])
def ussd(request):
    """Minimal USSD gateway endpoint.

    Expects form fields ``sessionId``, ``phoneNumber``, ``text`` (the
    *-separated path). Returns a plain-text ``CON``/``END`` menu, per the
    Africa's Talking-style contract most Kenyan aggregators use.
    """
    from apps.messaging.services import ussd_session_handler

    session_id = request.data.get("sessionId", "")
    phone = request.data.get("phoneNumber", "")
    text = request.data.get("text", "")
    reply = ussd_session_handler(session_id, phone, text)
    return HttpResponse(reply, content_type="text/plain")


# -- staff read-only M-Pesa ledger ---------------------------------------
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def mpesa_transaction_list(request):
    qs = MpesaTransaction.objects.select_related("payment_instruction").order_by("-received_at")
    user = request.user
    if not user.is_superuser:
        # Scope by the payment instruction's region where possible.
        regions = list(user.assigned_regions.values_list("region_id", flat=True)) \
            if hasattr(user, "assigned_regions") else []
        if regions:
            from django.db.models import Q
            qs = qs.filter(Q(payment_instruction__region__in=regions)
                           | Q(payment_instruction__isnull=True))
        else:
            qs = qs.none()
    return Response(MpesaTransactionSerializer(qs, many=True).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def mpesa_transaction_detail(request, pk):
    txn = get_object_or_404(MpesaTransaction, pk=pk)
    user = request.user
    if not user.is_superuser and txn.payment_instruction_id:
        regions = list(user.assigned_regions.values_list("region_id", flat=True)) \
            if hasattr(user, "assigned_regions") else []
        if txn.payment_instruction.region_id not in regions:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(MpesaTransactionSerializer(txn).data)
