"""Staff API routes (34.1): one router per resource, thin viewsets."""
from django.urls import include, path
from rest_framework.permissions import IsAuthenticated
from rest_framework.routers import DefaultRouter

from apps.accounts.views import StaffUserViewSet
from apps.people.views import (YouthViewSet, GroupViewSet, RegisterPartyViewSet,
                               EligibilityCheckViewSet, ConsentViewSet, GroupMembershipViewSet)
from apps.training.views import (TrainingEventViewSet, ConsultationEventViewSet,
                                 AttendanceViewSet, AssessmentViewSet)
from apps.land.views import ParcelViewSet, LeaseViewSet, PlotViewSet, PlotAllocationViewSet
from apps.inputs.views import (InputItemViewSet, StoreViewSet, PurchaseRequestViewSet,
                               PurchaseOrderViewSet, GoodsReceiptViewSet, InputDistributionViewSet)
from apps.forms.views import (FormDefinitionViewSet, FormVersionViewSet, FormAssignmentViewSet,
                              ReportingObligationViewSet, SubmissionViewSet,
                              SubmissionAnswerViewSet, SubmissionMediaViewSet)
from apps.fieldwork.views import FieldVisitViewSet, IssueViewSet, InterventionViewSet
from apps.harvest.views import (HarvestLotViewSet, AggregationViewSet, SaleViewSet,
                                SettlementViewSet, PaymentBatchViewSet, PaymentInstructionViewSet)
from apps.accounting.views import (AccountViewSet, JournalEntryViewSet, BudgetViewSet,
                                   FundViewSet, AccountingPeriodViewSet, BudgetLineViewSet,
                                   BankAccountViewSet, StatementLineViewSet)
from apps.projects.views import (TaskViewSet, CalendarEventViewSet, MilestoneViewSet,
                                 RiskViewSet, WorkplanItemViewSet, MeetingViewSet,
                                 dashboard_pm, dashboard_region, calendar_export_ics)
from apps.messaging.views import MessageTemplateViewSet, NotificationViewSet
from apps.reporting.views import IndicatorViewSet, ReportDraftViewSet
from apps.config_rules.views import (ConfigSettingViewSet, ConfigVersionViewSet,
                                     ApprovalRequestViewSet, config_effective)
from apps.geography.views import ProjectViewSet, RegionViewSet, SiteViewSet
from apps.seasons.views import (SeasonViewSet, CropViewSet, SeasonCropViewSet,
                                GrowthStageViewSet, CropCalendarEntryViewSet)
from apps.audit.views import AuditLogViewSet, DocumentViewSet
from apps.core.views import sync_health


class _ManageUsersPermission(IsAuthenticated):
    """Staff-user admin: superuser, or a user holding a manage-users
    permission (Django's accounts.change_staffuser / add_staffuser)."""

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        user = request.user
        return bool(user.is_superuser or user.has_perm("accounts.change_staffuser")
                    or user.has_perm("accounts.add_staffuser"))


class StaffUserAdminViewSet(StaffUserViewSet):
    """Tightened staff-user admin: the base viewset is open to any staff
    member; this one is superuser / manage-users only (403 otherwise)."""
    permission_classes = [_ManageUsersPermission]
    search_fields = ["email", "username", "first_name", "last_name"]


router = DefaultRouter()
for prefix, vs in [
    ("staff-users", StaffUserAdminViewSet),
    ("projects", ProjectViewSet), ("regions", RegionViewSet), ("sites", SiteViewSet),
    ("seasons", SeasonViewSet), ("crops", CropViewSet), ("season-crops", SeasonCropViewSet),
    ("growth-stages", GrowthStageViewSet), ("crop-calendar-entries", CropCalendarEntryViewSet),
    ("youths", YouthViewSet), ("groups", GroupViewSet), ("parties", RegisterPartyViewSet),
    ("eligibility-checks", EligibilityCheckViewSet), ("consents", ConsentViewSet),
    ("group-memberships", GroupMembershipViewSet),
    ("training-events", TrainingEventViewSet), ("consultations", ConsultationEventViewSet),
    ("attendance", AttendanceViewSet), ("assessments", AssessmentViewSet),
    ("parcels", ParcelViewSet), ("leases", LeaseViewSet), ("plots", PlotViewSet),
    ("plot-allocations", PlotAllocationViewSet),
    ("input-items", InputItemViewSet), ("stores", StoreViewSet),
    ("purchase-requests", PurchaseRequestViewSet), ("purchase-orders", PurchaseOrderViewSet),
    ("goods-receipts", GoodsReceiptViewSet),
    ("distributions", InputDistributionViewSet),
    ("form-definitions", FormDefinitionViewSet), ("form-versions", FormVersionViewSet),
    ("form-assignments", FormAssignmentViewSet), ("obligations", ReportingObligationViewSet),
    ("submissions", SubmissionViewSet), ("submission-answers", SubmissionAnswerViewSet),
    ("submission-media", SubmissionMediaViewSet),
    ("field-visits", FieldVisitViewSet), ("issues", IssueViewSet), ("interventions", InterventionViewSet),
    ("harvest-lots", HarvestLotViewSet), ("aggregations", AggregationViewSet),
    ("sales", SaleViewSet), ("settlements", SettlementViewSet),
    ("payment-batches", PaymentBatchViewSet), ("payments", PaymentInstructionViewSet),
    ("accounts", AccountViewSet), ("funds", FundViewSet),
    ("accounting-periods", AccountingPeriodViewSet), ("journals", JournalEntryViewSet),
    ("budgets", BudgetViewSet), ("budget-lines", BudgetLineViewSet),
    ("bank-accounts", BankAccountViewSet), ("statement-lines", StatementLineViewSet),
    ("tasks", TaskViewSet), ("calendar-events", CalendarEventViewSet),
    ("milestones", MilestoneViewSet), ("risks", RiskViewSet),
    ("workplan-items", WorkplanItemViewSet), ("meetings", MeetingViewSet),
    ("report-drafts", ReportDraftViewSet), ("indicators", IndicatorViewSet),
    ("message-templates", MessageTemplateViewSet),
    ("notifications", NotificationViewSet),
    ("config-settings", ConfigSettingViewSet), ("config-versions", ConfigVersionViewSet),
    ("approvals", ApprovalRequestViewSet),
    ("audit-logs", AuditLogViewSet), ("documents", DocumentViewSet),
]:
    router.register(prefix, vs, basename=prefix)

urlpatterns = [
    path("", include(router.urls)),
    path("dashboard/pm/", dashboard_pm, name="dashboard-pm"),
    path("dashboard/region/<uuid:region_id>/", dashboard_region, name="dashboard-region"),
    path("sync-health/", sync_health, name="sync-health"),
    path("config/effective/", config_effective, name="config-effective"),
    path("calendar/export.ics", calendar_export_ics, name="calendar-export-ics"),
    path("calendar/", include("apps.projects.calendar_urls")),
]
