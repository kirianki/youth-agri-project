"""Staff viewset base + shared staff function views.

ScopedModelViewSet: auth + region scope, optimistic-locking PATCH (409 on
stale/missing version), soft-delete, search/order/explicit query-param
filtering, and a generic guarded ``transition`` action driven by each
viewset's ALLOWED_TRANSITIONS map.
"""
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.exceptions import error_payload
from apps.core.services import InvalidTransition, MakerCheckerError, guarded_transition

# First segment of a dotted lookup that reaches the owning region, in
# preference order. Used when a model has no direct `region` FK.
_SCOPE_LOOKUPS = [
    "region",
    "season_crop__region",
    "group__region",
    "youth__region",
    "plot_allocation__region",
    "store__region",
    "order__region",
    "receipt__order__region",
    "request__region",
    "settlement__region",
    "aggregation__region",
    "lot__region",
    "submission__region",
    "assignment__region",
]

# Explicit query-param -> model field (direct FKs use the _id form).
_FILTER_PARAMS = [
    "status", "region", "season", "season_crop", "group", "youth",
    "event_type", "category", "party_type", "training_type", "scope_type",
    "match_status", "result", "payee_type", "method", "channel",
    "account_type", "is_active", "purpose",
]


def _model_fields(model):
    return {f.name: f for f in model._meta.fields}


def _scope_lookup(model):
    fields = _model_fields(model)
    for lookup in _SCOPE_LOOKUPS:
        first = lookup.split("__")[0]
        if first in fields:
            return lookup
    return None


def _lookup_for(model, param):
    """Return a queryset lookup for an explicit query param, or None."""
    fields = _model_fields(model)
    if param == "region":
        scope = _scope_lookup(model)
        if scope is None:
            return None
        return scope if scope != "region" else "region_id"
    if param not in fields:
        return None
    field = fields[param]
    if field.is_relation:
        return f"{param}_id"
    return param


class ScopedModelViewSet(viewsets.ModelViewSet):
    """Thin viewset: auth + scope, business rules live in services."""
    permission_classes = [IsAuthenticated]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = []
    ordering_fields = ["created_at", "updated_at"]
    # Set on a viewset to override the auto-detected region lookup.
    scope_region_field = None

    def get_queryset(self):
        qs = super().get_queryset()
        model = qs.model
        fields = _model_fields(model)
        if "is_deleted" in fields:
            qs = qs.filter(is_deleted=False)
        user = self.request.user
        if not user.is_superuser:
            lookup = self.scope_region_field
            if lookup is None:
                lookup = _scope_lookup(model)
            if lookup:
                regions = []
                if hasattr(user, "assigned_regions"):
                    regions = list(user.assigned_regions.values_list("region_id", flat=True))
                qs = qs.filter(**{f"{lookup}__in": regions}) if regions else qs.none()
        # Explicit query-param filtering (no django-filter dependency).
        params = self.request.query_params
        for param in _FILTER_PARAMS:
            value = params.get(param)
            if value in (None, ""):
                continue
            lookup = _lookup_for(model, param)
            if lookup is None:
                continue
            try:
                qs = qs.filter(**{lookup: value})
            except (ValueError, TypeError):
                continue
        # Stable default ordering (avoids unordered-pagination warnings).
        if "created_at" in fields:
            qs = qs.order_by("-created_at")
        elif "date_joined" in fields:
            qs = qs.order_by("-date_joined")
        return qs

    # -- audit fields ---------------------------------------------------
    def perform_create(self, serializer):
        kwargs = {}
        fields = _model_fields(serializer.Meta.model)
        if "created_by" in fields:
            kwargs["created_by"] = self.request.user
        if "updated_by" in fields:
            kwargs["updated_by"] = self.request.user
        serializer.save(**kwargs)

    def perform_update(self, serializer):
        kwargs = {}
        if "updated_by" in _model_fields(serializer.Meta.model):
            kwargs["updated_by"] = self.request.user
        serializer.save(**kwargs)

    # -- optimistic locking ---------------------------------------------
    def partial_update(self, request, *args, **kwargs):
        obj = self.get_object()
        if any(f.name == "version" for f in obj._meta.fields):
            data = request.data
            supplied = data.get("version") if hasattr(data, "get") else None
            if supplied is None:
                return Response(
                    error_payload(
                        "version_conflict",
                        "PATCH requires the current `version` in the payload.",
                        fields={"version": ["This field is required."]},
                    ),
                    status=status.HTTP_409_CONFLICT,
                )
            try:
                supplied = int(supplied)
            except (TypeError, ValueError):
                supplied = None
            if supplied != obj.version:
                return Response(
                    error_payload(
                        "version_conflict",
                        f"Stale version: current version is {obj.version}.",
                        fields={"version": [f"Current version is {obj.version}."]},
                    ),
                    status=status.HTTP_409_CONFLICT,
                )
        return super().partial_update(request, *args, **kwargs)

    # -- soft delete ------------------------------------------------------
    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        if not any(f.name == "is_deleted" for f in obj._meta.fields):
            return Response(
                error_payload(
                    "method_not_allowed",
                    f"{obj.__class__.__name__} cannot be deleted.",
                    fields={},
                ),
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )
        obj.is_deleted = True
        obj.deleted_at = timezone.now()
        if any(f.name == "deleted_by" for f in obj._meta.fields):
            obj.deleted_by = request.user
        obj.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at", "version"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    # -- guarded transitions ----------------------------------------------
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        obj = self.get_object()
        allowed = getattr(self, "ALLOWED_TRANSITIONS", None)
        if not allowed:
            return Response(
                error_payload("transition_not_supported",
                              f"{obj.__class__.__name__} has no guarded transitions."),
                status=status.HTTP_400_BAD_REQUEST,
            )
        to_status = (request.data or {}).get("to_status")
        reason = (request.data or {}).get("reason", "")
        if not to_status:
            return Response(
                error_payload("validation_error", "`to_status` is required.",
                              fields={"to_status": ["This field is required."]}),
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            guarded_transition(obj, to_status, allowed, actor=request.user, reason=reason)
        except MakerCheckerError as exc:
            return Response(error_payload("maker_checker", str(exc)),
                            status=status.HTTP_403_FORBIDDEN)
        except InvalidTransition as exc:
            return Response(error_payload("invalid_transition", str(exc)),
                            status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sync_health(request):
    """GET /staff/sync-health/: outbox backlog, recent sync batches,
    failed payments, last obligation-sweep time."""
    from apps.core.models import OutboxEvent
    from apps.forms.models import ReportingObligation
    from apps.harvest.models import PaymentInstruction
    from apps.sync.models import SyncBatch

    failed = PaymentInstruction.objects.filter(status="failed")
    # No persisted sweep timestamp exists; the most recent obligation
    # status change is the best available proxy for the last sweep run.
    last_sweep = ReportingObligation.objects.order_by("-updated_at").values_list(
        "updated_at", flat=True).first()
    return Response({
        "unprocessed_outbox_events": OutboxEvent.objects.filter(processed_at__isnull=True).count(),
        "recent_sync_batches": list(
            SyncBatch.objects.order_by("-received_at").values(
                "id", "received_at", "item_count", "accepted_count", "rejected_count"
            )[:10]
        ),
        "failed_payments": failed.count(),
        "failed_payment_ids": [str(i) for i in failed.values_list("id", flat=True)[:20]],
        "last_obligation_sweep_at": last_sweep,
    })
