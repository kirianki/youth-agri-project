from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .models import InputItem, Store, PurchaseRequest, PurchaseOrder, GoodsReceipt, InputDistribution
from .serializers import (InputItemSerializer, StoreSerializer, PurchaseRequestSerializer,
                          PurchaseOrderSerializer, GoodsReceiptSerializer, InputDistributionSerializer)
from .services import (PURCHASE_REQUEST_TRANSITIONS, PURCHASE_ORDER_TRANSITIONS,
                       DISTRIBUTION_TRANSITIONS, InsufficientStock, IssueGateError,
                       acknowledge_distribution, check_issue_gates, issue_distribution)
class InputItemViewSet(ScopedModelViewSet):
    queryset = InputItem.objects.filter(is_deleted=False); serializer_class = InputItemSerializer
    search_fields = ["name", "code"]
class StoreViewSet(ScopedModelViewSet):
    queryset = Store.objects.filter(is_deleted=False); serializer_class = StoreSerializer
    search_fields = ["name"]
class PurchaseRequestViewSet(ScopedModelViewSet):
    queryset = PurchaseRequest.objects.filter(is_deleted=False); serializer_class = PurchaseRequestSerializer
    search_fields = ["code", "justification"]
    ALLOWED_TRANSITIONS = PURCHASE_REQUEST_TRANSITIONS
class PurchaseOrderViewSet(ScopedModelViewSet):
    queryset = PurchaseOrder.objects.filter(is_deleted=False); serializer_class = PurchaseOrderSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = PURCHASE_ORDER_TRANSITIONS
class GoodsReceiptViewSet(ScopedModelViewSet):
    queryset = GoodsReceipt.objects.filter(is_deleted=False); serializer_class = GoodsReceiptSerializer
    search_fields = ["delivery_note_ref"]
class InputDistributionViewSet(ScopedModelViewSet):
    queryset = InputDistribution.objects.filter(is_deleted=False); serializer_class = InputDistributionSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = DISTRIBUTION_TRANSITIONS

    @action(detail=True, methods=["get"])
    def gates(self, request, pk=None):
        return Response(check_issue_gates(self.get_object()))

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        obj = self.get_object()
        try:
            issue_distribution(obj, request.user)
        except InsufficientStock as exc:
            return Response(error_payload("insufficient_stock", str(exc)), status=status.HTTP_409_CONFLICT)
        except IssueGateError as exc:
            return Response(error_payload("issue_gates_not_met", str(exc)), status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        obj = self.get_object()
        method = (request.data or {}).get("method", "")
        name = (request.data or {}).get("name", "")
        if not method or not name:
            return Response(error_payload("validation_error", "`method` and `name` are required.",
                                          fields={"method": ["This field is required."], "name": ["This field is required."]}),
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            acknowledge_distribution(obj, method=method, name=name, actor=request.user)
        except IssueGateError as exc:
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)
