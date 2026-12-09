"""M-Pesa Daraja integration (design §17, §40).

Modes
-----
* Mock mode (default): ``MPESA_MOCK_MODE`` is true unless it is explicitly
  ``"false"`` *and* Daraja credentials are set. Mock mode never touches the
  network and returns deterministic fake successes, so every function here
  is safe to call in tests and local dev.
* Real mode: OAuth + B2C payment / transaction-status / reversal against
  the Daraja sandbox or production base URL.

Safety rules
------------
* Full phone numbers are never logged — only the last 4 digits.
* A timeout is never treated as a failure to re-send: timeouts go to a
  status query + manual review instead (§40).
* Callbacks are idempotent: a duplicate or out-of-order callback returns
  the existing outcome without re-applying it.
"""
import logging
import os
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

import requests

from apps.harvest.models import PaymentInstruction
from .models import MpesaTransaction

logger = logging.getLogger(__name__)

SANDBOX_BASE = "https://sandbox.safaricom.co.ke"
PRODUCTION_BASE = "https://api.safaricom.co.ke"
TOKEN_CACHE_KEY = "mpesa:daraja:access_token"
TOKEN_CACHE_TTL = 3500  # Daraja tokens live 3600s; refresh a little early.


class ProviderError(Exception):
    """Daraja (or another provider) rejected the request / is unreachable."""


def _env(name, default=None):
    """Settings first, environment fallback, so tests can override either."""
    value = getattr(settings, name, None)
    if value in (None, ""):
        value = os.environ.get(name, default)
    return value if value not in (None, "") else default


def _mock_mode():
    """True unless MPESA_MOCK_MODE=false AND credentials are present."""
    flag = str(_env("MPESA_MOCK_MODE", "true")).strip().lower()
    if flag == "false" and _env("MPESA_CONSUMER_KEY") and _env("MPESA_CONSUMER_SECRET"):
        return False
    return True


def _last4(phone):
    return str(phone or "")[-4:] if phone else ""


def resolve_payee_phone(instruction):
    """Return (phone_e164, last4) for a payment instruction's payee.

    Youth -> mpesa_phone_e164 (falling back to phone_e164); group -> the
    active treasurer's M-Pesa phone; party -> payment_phone (decrypted on
    read) falling back to phone_e164. Raises ProviderError if none exists.
    """
    phone = ""
    if instruction.payee_type == "youth" and instruction.youth_id:
        youth = instruction.youth
        phone = youth.mpesa_phone_e164 or youth.phone_e164
    elif instruction.payee_type == "group" and instruction.group_id:
        treasurer = (
            instruction.group.memberships.filter(role="treasurer", left_on__isnull=True)
            .select_related("youth").first()
        )
        if treasurer is not None:
            phone = treasurer.youth.mpesa_phone_e164 or treasurer.youth.phone_e164
    elif instruction.party_id:
        party = instruction.party
        phone = party.payment_phone or party.phone_e164
    if not phone:
        raise ProviderError(
            f"No M-Pesa phone on file for payment {instruction.code} "
            f"(payee_type={instruction.payee_type})"
        )
    return phone, _last4(phone)


def _set_instruction_status(instruction, status, **extra):
    instruction.status = status
    for key, value in extra.items():
        setattr(instruction, key, value)
    instruction.save(update_fields=["status", *extra.keys(), "updated_at"])
    return instruction


class DarajaClient:
    """Thin Daraja B2C client. One instance per call site; stateless."""

    def __init__(self, *, consumer_key=None, consumer_secret=None, shortcode=None,
                 callback_base_url=None, env=None, mock_mode=None, initiator=None):
        self.consumer_key = consumer_key or _env("MPESA_CONSUMER_KEY")
        self.consumer_secret = consumer_secret or _env("MPESA_CONSUMER_SECRET")
        self.shortcode = shortcode or _env("MPESA_SHORTCODE", "")
        self.callback_base_url = (callback_base_url or _env("MPESA_CALLBACK_BASE_URL", "")).rstrip("/")
        self.env = (env or _env("MPESA_ENV", "sandbox")).lower()
        self.initiator = initiator or _env("MPESA_INITIATOR") or self.shortcode
        self.mock_mode = _mock_mode() if mock_mode is None else bool(mock_mode)
        self.base_url = PRODUCTION_BASE if self.env == "production" else SANDBOX_BASE

    # -- auth -------------------------------------------------------------
    def get_access_token(self):
        """OAuth token, cached in Django's cache. Mock returns a fake token."""
        if self.mock_mode:
            return "mock-token"
        try:
            cached = cache.get(TOKEN_CACHE_KEY)
        except Exception:  # cache (Redis) down must not block payments
            cached = None
        if cached:
            return cached
        try:
            resp = requests.get(
                f"{self.base_url}/oauth/v1/generate?grant_type=client_credentials",
                auth=(self.consumer_key, self.consumer_secret), timeout=10,
            )
        except requests.RequestException as exc:
            raise ProviderError(f"Daraja OAuth unreachable: {exc}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"Daraja OAuth failed ({resp.status_code})")
        token = resp.json().get("access_token")
        if not token:
            raise ProviderError("Daraja OAuth returned no access token")
        try:
            cache.set(TOKEN_CACHE_KEY, token, TOKEN_CACHE_TTL)
        except Exception:
            pass
        return token

    def _post(self, path, payload, token):
        try:
            resp = requests.post(
                f"{self.base_url}{path}", json=payload,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                timeout=15,
            )
        except requests.RequestException as exc:
            raise ProviderError(f"Daraja request to {path} failed: {exc}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"Daraja {path} returned HTTP {resp.status_code}: {resp.text[:300]}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError(f"Daraja {path} returned non-JSON: {resp.text[:300]}") from exc
        if str(data.get("ResponseCode")) not in ("0", ""):
            raise ProviderError(
                f"Daraja {path} rejected: {data.get('ResponseDescription') or data}"
            )
        return data

    # -- B2C payment ------------------------------------------------------
    def b2c_payment(self, instruction):
        """Send one approved/failed/sent instruction via B2C.

        The OriginatorConversationID is the instruction's idempotency key
        (``pay-<instruction_id>``), so a Daraja-side duplicate is the same
        payment. Never call this on a timeout alone — use
        :meth:`query_transaction_status` first. ``sent`` is accepted because
        the harvest send flow marks the instruction sent when it enqueues
        this call; draft/cancelled/reversed/confirmed instructions are
        still refused, and the idempotency guard in send_mpesa_payment
        prevents a second Daraja call for the same instruction.
        """
        if instruction.status not in ("approved", "failed", "sent"):
            raise ProviderError(
                f"Cannot send payment {instruction.code} in status {instruction.status!r}; "
                "expected 'approved', 'failed' (retry after a status query) or 'sent'."
            )
        if instruction.method != "mpesa_b2c":
            raise ProviderError(f"Payment {instruction.code} is not an M-Pesa payment")
        phone, last4 = resolve_payee_phone(instruction)
        instruction.destination_last4 = last4
        originator_id = instruction.idempotency_key or f"pay-{instruction.pk}"
        if self.mock_mode:
            data = {
                "ConversationID": f"mock-{instruction.code}",
                "OriginatorConversationID": originator_id,
                "ResponseCode": "0",
                "ResponseDescription": "Accept the service request successfully.",
            }
        else:
            token = self.get_access_token()
            payload = {
                "InitiatorName": self.initiator,
                "SecurityCredential": _env("MPESA_SECURITY_CREDENTIAL", ""),
                "CommandID": "BusinessPayment",
                "Amount": str(instruction.amount),
                "PartyA": self.shortcode,
                "PartyB": phone,
                "Remarks": f"Payment {instruction.code}",
                "QueueTimeOutURL": f"{self.callback_base_url}/api/v1/webhooks/mpesa/timeout/",
                "ResultURL": f"{self.callback_base_url}/api/v1/webhooks/mpesa/b2c-result/",
                "Occasion": instruction.code,
                "OriginatorConversationID": originator_id,
            }
            data = self._post("/mpesa/b2c/v1/paymentrequest", payload, token)
        with transaction.atomic():
            txn = MpesaTransaction.objects.create(
                direction="b2c",
                conversation_id=data.get("ConversationID", ""),
                transaction_id=data.get("TransactionID") or None,
                phone_last4=last4,
                amount=instruction.amount,
                result_code=str(data.get("ResponseCode", "0")),
                raw_callback={"request": {"originator_conversation_id": originator_id},
                              "response": data},
                payment_instruction=instruction,
            )
            _set_instruction_status(
                instruction, "sent", sent_at=timezone.now(),
                failure_reason="", destination_last4=last4,
            )
        logger.info("B2C sent for %s (last4=%s, conversation=%s)",
                    instruction.code, last4, txn.conversation_id)
        return {"transaction": txn, "response": data}

    # -- status query -----------------------------------------------------
    def query_transaction_status(self, conversation_id):
        """B2C transaction-status query. Mock returns 'confirmed'.

        Returns a normalised dict: {"status": "confirmed"|"failed"|"unknown",
        "result_code": str|None, "raw": {...}}.
        """
        if self.mock_mode:
            return {"status": "confirmed", "result_code": "0",
                    "raw": {"ConversationID": conversation_id, "mock": True}}
        token = self.get_access_token()
        payload = {
            "Initiator": self.initiator,
            "SecurityCredential": _env("MPESA_SECURITY_CREDENTIAL", ""),
            "CommandID": "TransactionStatusQuery",
            "TransactionID": conversation_id,
            "PartyA": self.shortcode,
            "IdentifierType": "4",
            "ResultURL": f"{self.callback_base_url}/api/v1/webhooks/mpesa/b2c-result/",
            "QueueTimeOutURL": f"{self.callback_base_url}/api/v1/webhooks/mpesa/timeout/",
            "Remarks": f"Status query {conversation_id}",
            "Occasion": conversation_id,
        }
        data = self._post("/mpesa/b2c/v1/transactionstatus", payload, token)
        result_code = str(data.get("ResultCode", ""))
        status = {"0": "confirmed"}.get(result_code, "unknown")
        return {"status": status, "result_code": result_code or None, "raw": data}

    # -- callbacks --------------------------------------------------------
    @staticmethod
    def _result_params(payload):
        """Flatten Daraja ResultParameters into a plain dict."""
        params = {}
        result = payload.get("Result", payload)
        for item in result.get("ResultParameters", {}).get("ResultParameter", []) or []:
            key, value = item.get("Key"), item.get("Value")
            if key:
                params[key] = value
        return params

    @staticmethod
    def _find_transaction(payload):
        """Find the MpesaTransaction for a callback, by TransactionID then
        ConversationID. Returns (txn_or_None, instruction_or_None)."""
        result = payload.get("Result", payload)
        txn_id = result.get("TransactionID") or None
        conv_id = result.get("ConversationID") or None
        originator_id = result.get("OriginatorConversationID") or None
        txn = None
        if txn_id:
            txn = MpesaTransaction.objects.filter(transaction_id=txn_id).first()
        if txn is None and conv_id:
            txn = MpesaTransaction.objects.filter(conversation_id=conv_id).first()
        instruction = None
        if txn is not None and txn.payment_instruction_id:
            instruction = txn.payment_instruction
        if instruction is None and originator_id:
            instruction = PaymentInstruction.objects.filter(
                idempotency_key=originator_id).first()
        return txn, instruction

    def process_b2c_result(self, payload):
        """Apply a B2C Result callback idempotently.

        Duplicate callback -> returns the existing outcome without
        re-applying. Out-of-order callback (arrives before/after the send
        row exists) still resolves via OriginatorConversationID.
        """
        result = payload.get("Result", payload)
        result_code = str(result.get("ResultCode", ""))
        params = self._result_params(payload)
        txn, instruction = self._find_transaction(payload)
        with transaction.atomic():
            if txn is not None and txn.processed_at is not None:
                return {"duplicate": True, "transaction_id": txn.pk,
                        "instruction_status": instruction.status if instruction else None,
                        "result_code": txn.result_code}
            if txn is None:
                amount = params.get("TransactionAmount")
                txn = MpesaTransaction.objects.create(
                    direction="b2c",
                    conversation_id=result.get("ConversationID", ""),
                    transaction_id=result.get("TransactionID") or None,
                    phone_last4=(instruction.destination_last4
                                 if instruction is not None else ""),
                    amount=Decimal(str(amount)) if amount not in (None, "") else Decimal("0"),
                    result_code=result_code,
                    raw_callback=payload,
                    payment_instruction=instruction,
                )
            else:
                # Keep reversal markers recorded at send time: the raw
                # callback payload itself carries no reversal linkage.
                merged = dict(payload)
                for key in ("reversal", "reversal_of_instruction_id", "reversal_reason"):
                    if key in (txn.raw_callback or {}):
                        merged[key] = txn.raw_callback[key]
                txn.raw_callback = merged
                txn.result_code = result_code
                if result.get("TransactionID"):
                    txn.transaction_id = result["TransactionID"]
                if instruction is not None:
                    txn.payment_instruction = instruction
            txn.processed_at = timezone.now()
            txn.save()
            outcome = {"duplicate": False, "transaction_id": txn.pk,
                       "result_code": result_code}
            if instruction is None:
                outcome["instruction_status"] = None
                return outcome
            if result_code == "0":
                _set_instruction_status(instruction, "confirmed",
                                        confirmed_at=timezone.now(), failure_reason="")
                outcome["instruction_status"] = "confirmed"
                # If this confirmed a reversal, the original is now reversed.
                reversal_of = (txn.raw_callback or {}).get("reversal_of_instruction_id")
                if reversal_of:
                    original = PaymentInstruction.objects.filter(pk=reversal_of).first()
                    if original is not None and original.status == "confirmed":
                        _set_instruction_status(original, "reversed")
                        outcome["reversed_instruction"] = str(original.pk)
                self._notify_payment_sent(instruction)
            else:
                desc = result.get("ResultDesc", "") or "Daraja reported failure"
                _set_instruction_status(instruction, "failed", failure_reason=desc)
                outcome["instruction_status"] = "failed"
                outcome["failure_reason"] = desc
            return outcome

    def process_b2c_timeout(self, payload):
        """Apply a B2C timeout callback.

        Marks the instruction failed-with-timeout and queues a status-query
        + manual-review notification. NEVER re-sends here.
        """
        txn, instruction = self._find_transaction(payload)
        with transaction.atomic():
            if txn is not None and txn.processed_at is not None:
                return {"duplicate": True, "transaction_id": txn.pk,
                        "instruction_status": instruction.status if instruction else None}
            if txn is None:
                txn = MpesaTransaction.objects.create(
                    direction="b2c",
                    conversation_id=payload.get("ConversationID", ""),
                    transaction_id=payload.get("TransactionID") or None,
                    phone_last4="",
                    amount=instruction.amount if instruction else Decimal("0"),
                    result_code="timeout",
                    raw_callback=payload,
                    payment_instruction=instruction,
                )
            else:
                txn.raw_callback = payload
                txn.result_code = "timeout"
                if instruction is not None:
                    txn.payment_instruction = instruction
            txn.processed_at = timezone.now()
            txn.save()
            outcome = {"duplicate": False, "transaction_id": txn.pk}
            if instruction is not None:
                _set_instruction_status(
                    instruction, "failed",
                    failure_reason="B2C timeout — outcome unknown. Status query "
                    "required; do NOT re-send without manual review.")
                outcome["instruction_status"] = "failed"
                self._notify_payment_timeout(instruction)
            return outcome

    # -- reversal ---------------------------------------------------------
    def reverse_payment(self, instruction, reason, actor=None):
        """Start a reversal of a confirmed payment.

        Creates a reversal PaymentInstruction and sends it via B2C. The
        original is marked ``reversed`` only when the reversal callback
        confirms (see :meth:`process_b2c_result`) — never here.
        """
        if instruction.status != "confirmed":
            raise ProviderError(
                f"Cannot reverse payment {instruction.code} in status "
                f"{instruction.status!r}; only 'confirmed' payments reverse.")
        from apps.core.services import next_code
        with transaction.atomic():
            reversal = PaymentInstruction.objects.create(
                code=next_code("PAY"),
                payee_type=instruction.payee_type,
                youth=instruction.youth, group=instruction.group,
                party=instruction.party, region=instruction.region,
                amount=instruction.amount, method=instruction.method,
                destination_last4=instruction.destination_last4,
                status="approved",
                settlement_line=instruction.settlement_line,
                batch=instruction.batch,
                approved_by=actor,
                idempotency_key=f"pay-reversal-{instruction.pk}",
            )
            result = self.b2c_payment(reversal)
            txn = result["transaction"]
            raw = dict(txn.raw_callback or {})
            raw["reversal"] = True
            raw["reversal_of_instruction_id"] = str(instruction.pk)
            raw["reversal_reason"] = reason
            txn.raw_callback = raw
            txn.save(update_fields=["raw_callback"])
        logger.info("Reversal started for %s (reason=%s, reversal=%s)",
                    instruction.code, reason, reversal.code)
        return {"reversal_instruction": reversal, "transaction": txn}

    # -- youth notifications (best-effort; never break the payment) -------
    @staticmethod
    def _notify_payment_sent(instruction):
        try:
            from apps.messaging.services import queue_notification
            if instruction.payee_type == "youth" and instruction.youth_id:
                youth = instruction.youth
                queue_notification(
                    template_key="payment_sent", recipient_type="youth",
                    recipient_id=str(youth.pk), phone=youth.phone_e164,
                    body_vars={"amount": str(instruction.amount)},
                    channel="sms", related_type="PaymentInstruction",
                    related_id=str(instruction.pk), language=youth.preferred_language,
                )
        except Exception:  # noqa: BLE001 - notification must never break payment
            logger.exception("Failed to queue payment_sent notification for %s",
                             instruction.code)

    @staticmethod
    def _notify_payment_timeout(instruction):
        try:
            from apps.messaging.services import queue_notification
            queue_notification(
                template_key="payment_failed", recipient_type="staff",
                recipient_id=str(instruction.approved_by_id or ""),
                phone="", body_vars={"code": instruction.code,
                                    "amount": str(instruction.amount)},
                channel="in_app", related_type="PaymentInstruction",
                related_id=str(instruction.pk),
            )
        except Exception:  # noqa: BLE001
            logger.exception("Failed to queue payment timeout notification for %s",
                             instruction.code)


def get_client():
    """Default DarajaClient from settings/env."""
    return DarajaClient()
