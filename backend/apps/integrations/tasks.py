"""M-Pesa retry + reconciliation (design §40).

Retry rule: a failed instruction is only re-sent after a Daraja
transaction-status query. If the query says the money already went out,
the instruction is marked confirmed instead of re-sent. After 3 failed
attempts the instruction is left for the manual queue and finance is
notified. Timeouts are never retried here — they need manual review.
"""
import logging
from datetime import timedelta

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from apps.accounting.models import StatementLine
from apps.harvest.models import PaymentInstruction
from .models import MpesaTransaction
from .services import DarajaClient, ProviderError

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


def _attempts(instruction):
    return MpesaTransaction.objects.filter(payment_instruction=instruction).count()


def _notify_manual_review(instruction, reason):
    from apps.messaging.services import queue_notification
    try:
        queue_notification(
            template_key="payment_failed", recipient_type="staff",
            recipient_id=str(instruction.approved_by_id or ""), phone="",
            body_vars={"code": instruction.code, "amount": str(instruction.amount)},
            channel="in_app", related_type="PaymentInstruction",
            related_id=str(instruction.pk),
        )
    except Exception:  # noqa: BLE001 - notification must never break the task
        logger.exception("Failed to queue manual-review notification for %s",
                         instruction.code)


@shared_task
def payment_retry():
    """Retry failed M-Pesa B2C sends, status-query first, max 3 attempts."""
    client = DarajaClient()
    retried = confirmed_via_query = left_for_manual = errors = 0
    failed = PaymentInstruction.objects.filter(
        method="mpesa_b2c", status="failed").select_related("youth", "group", "party")
    for instruction in failed:
        attempts = _attempts(instruction)
        if attempts >= MAX_ATTEMPTS:
            left_for_manual += 1
            _notify_manual_review(instruction, "max attempts reached")
            continue
        latest = (MpesaTransaction.objects.filter(payment_instruction=instruction)
                  .order_by("-received_at").first())
        try:
            if latest is not None and latest.conversation_id:
                query = client.query_transaction_status(latest.conversation_id)
                if query.get("status") == "confirmed":
                    instruction.status = "confirmed"
                    instruction.confirmed_at = timezone.now()
                    instruction.failure_reason = ""
                    instruction.save(update_fields=["status", "confirmed_at",
                                                    "failure_reason", "updated_at"])
                    confirmed_via_query += 1
                    continue
            client.b2c_payment(instruction)
            retried += 1
        except ProviderError as exc:
            errors += 1
            logger.warning("payment_retry failed for %s: %s", instruction.code, exc)
    return {"retried": retried, "confirmed_via_query": confirmed_via_query,
            "left_for_manual": left_for_manual, "errors": errors}


@shared_task
def mpesa_reconcile():
    """Match Daraja transactions to instructions and to bank statement lines.

    * Instruction match: the MpesaTransaction row already links to its
      PaymentInstruction (set at send / callback time).
    * Statement match: a StatementLine whose reference contains the
      transaction/conversation id, or whose amount + M-Pesa float account
      matches an unmatched confirmed transaction.
    Unmatched items older than 7 days are aged for the finance queue.
    """
    now = timezone.now()
    aged_cutoff = now - timedelta(days=7)
    matched_instructions = MpesaTransaction.objects.filter(
        direction="b2c", result_code="0",
        payment_instruction__isnull=False).count()
    matched_statements = 0
    unmatched = 0
    aged_unmatched = 0
    txns = (MpesaTransaction.objects.filter(direction="b2c", result_code="0")
            .select_related("payment_instruction"))
    for txn in txns:
        refs = [r for r in (txn.transaction_id, txn.conversation_id) if r]
        line = None
        for ref in refs:
            line = StatementLine.objects.filter(
                reference__icontains=ref, match_status="unmatched").first()
            if line is not None:
                break
        if line is None:
            line = StatementLine.objects.filter(
                amount=txn.amount, match_status="unmatched",
                bank_account__kind="mpesa_till").first()
        if line is not None:
            line.match_status = "auto_matched"
            line.save(update_fields=["match_status", "updated_at"])
            matched_statements += 1
        else:
            unmatched += 1
            if txn.received_at < aged_cutoff:
                aged_unmatched += 1
    return {"matched_instructions": matched_instructions,
            "matched_statements": matched_statements,
            "unmatched": unmatched, "aged_unmatched": aged_unmatched}


@shared_task
def send_mpesa_payment(payment_instruction_id):
    """Send one approved M-Pesa B2C payment (called by harvest send flow).

    Idempotent: if a transaction already exists for this instruction and
    the instruction is already sent/confirmed, the send is not repeated.
    A ProviderError marks the instruction failed (payment_retry will
    status-query before any re-send); the task itself never re-sends.
    """
    try:
        instruction = PaymentInstruction.objects.get(pk=payment_instruction_id)
    except PaymentInstruction.DoesNotExist:
        return {"sent": False, "reason": "instruction_not_found"}
    if instruction.method != "mpesa_b2c":
        return {"sent": False, "reason": "not_mpesa"}
    if instruction.status in ("confirmed", "reversed", "cancelled"):
        return {"sent": False, "reason": f"already_{instruction.status}"}
    if MpesaTransaction.objects.filter(payment_instruction=instruction).exists():
        # A send was already attempted/recorded for this instruction; the
        # callback or the retry task owns the outcome from here.
        return {"sent": False, "reason": "already_attempted"}
    try:
        DarajaClient().b2c_payment(instruction)
    except ProviderError as exc:
        instruction.status = "failed"
        instruction.failure_reason = str(exc)[:500]
        instruction.save(update_fields=["status", "failure_reason", "updated_at"])
        logger.warning("send_mpesa_payment failed for %s: %s", instruction.code, exc)
        return {"sent": False, "reason": "provider_error", "error": str(exc)[:500]}
    return {"sent": True, "instruction": instruction.code}
