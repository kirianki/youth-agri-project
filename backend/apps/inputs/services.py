"""Stock service: balances move only inside the movement transaction (15).
Stock can never go negative without an audited override."""
from decimal import Decimal
from django.db import transaction
from .models import StockBalance, StockMovement
class InsufficientStock(ValueError): pass
def move_stock(*, store, item, quantity, movement_type, moved_by, batch_no="", source_type="", source_id="", reason="", override_approved_by=None):
    with transaction.atomic():
        balance, _ = StockBalance.objects.select_for_update().get_or_create(store=store, item=item, batch_no=batch_no)
        new_balance = balance.quantity_on_hand + quantity
        if new_balance < 0 and override_approved_by is None:
            raise InsufficientStock(f"Insufficient stock for {item} in {store}: {balance.quantity_on_hand} on hand, {quantity} requested")
        balance.quantity_on_hand = new_balance; balance.save(update_fields=["quantity_on_hand"])
        return StockMovement.objects.create(store=store, item=item, batch_no=batch_no, movement_type=movement_type,
            quantity=quantity, source_type=source_type, source_id=source_id, moved_by=moved_by, reason=reason, override_approved_by=override_approved_by)


# Guarded transition maps.
PURCHASE_REQUEST_TRANSITIONS = {
    "draft": {"pending_approval", "cancelled"},
    "pending_approval": {"approved", "rejected", "cancelled"},
    "approved": {"ordered", "cancelled"},
    "rejected": set(),
    "ordered": set(),
    "cancelled": set(),
}
PURCHASE_ORDER_TRANSITIONS = {
    "draft": {"approved", "cancelled"},
    "approved": {"sent", "cancelled"},
    "sent": {"partially_received", "received", "cancelled"},
    "partially_received": {"received", "cancelled"},
    "received": set(),
    "cancelled": set(),
}
DISTRIBUTION_TRANSITIONS = {
    "planned": {"approved", "issued", "cancelled"},
    "approved": {"issued", "cancelled"},
    "issued": {"acknowledged", "cancelled"},
    "acknowledged": {"reconciled"},
    "reconciled": set(),
    "cancelled": set(),
}


class IssueGateError(ValueError):
    pass


def check_issue_gates(distribution):
    """Gates from config inputs.issue_gates (training_complete +
    plot_allocated). Returns {training_complete, plot_allocated, ok}."""
    from apps.config_rules.services import resolve
    from apps.training.services import youth_training_complete

    gates, _ = resolve("inputs.issue_gates", region=distribution.region,
                       season_crop=distribution.season_crop, group=distribution.group)
    if not isinstance(gates, dict):
        gates = {"training_complete": True, "plot_allocated": True}
    training_ok = True
    if gates.get("training_complete", True):
        if distribution.youth is not None:
            training_ok = youth_training_complete(distribution.youth)
        elif distribution.group is not None:
            members = distribution.group.memberships.filter(left_on__isnull=True).select_related("youth")
            youths = [m.youth for m in members]
            training_ok = bool(youths) and all(youth_training_complete(y) for y in youths)
        else:
            training_ok = False
    plot_ok = True
    if gates.get("plot_allocated", True):
        plot_ok = distribution.plot_allocation is not None and distribution.plot_allocation.status == "active"
    return {"training_complete": training_ok, "plot_allocated": plot_ok,
            "ok": bool(training_ok and plot_ok)}


def issue_distribution(distribution, actor):
    """planned/approved -> issued: check gates, move stock per line."""
    from django.utils import timezone
    from apps.core.services import transition as _transition

    if distribution.status not in ("planned", "approved"):
        raise IssueGateError(f"Distribution {distribution.code} is {distribution.status}, cannot issue")
    gates = check_issue_gates(distribution)
    if not gates["ok"]:
        missing = [k for k, v in gates.items() if k != "ok" and not v]
        raise IssueGateError(f"Issue gates not met: {', '.join(missing)}")
    with transaction.atomic():
        for line in distribution.lines.select_related("item"):
            move_stock(store=distribution.store, item=line.item, quantity=-line.quantity,
                       movement_type="issue", moved_by=actor,
                       source_type="InputDistribution", source_id=str(distribution.id),
                       reason=f"Issue {distribution.code}")
        distribution.issued_on = timezone.now().date()
        distribution.issued_by = actor
        distribution.save(update_fields=["issued_on", "issued_by", "updated_at", "version"])
        _transition(distribution, "issued", DISTRIBUTION_TRANSITIONS, actor=actor)
    return distribution


def acknowledge_distribution(distribution, *, method, name, actor):
    """issued -> acknowledged, recording how the recipient confirmed."""
    from django.utils import timezone
    from apps.core.services import transition as _transition

    if distribution.status != "issued":
        raise IssueGateError(f"Distribution {distribution.code} is {distribution.status}, cannot acknowledge")
    with transaction.atomic():
        distribution.acknowledgement_method = method
        distribution.acknowledged_by_name = name
        distribution.acknowledged_at = timezone.now()
        distribution.save(update_fields=["acknowledgement_method", "acknowledged_by_name",
                                         "acknowledged_at", "updated_at", "version"])
        _transition(distribution, "acknowledged", DISTRIBUTION_TRANSITIONS, actor=actor)
    return distribution
