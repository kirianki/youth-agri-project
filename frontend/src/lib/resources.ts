/**
 * Resource catalogue for the staff back office.
 * Every entry maps one UI list page to one real Django endpoint
 * (GET /api/v1/staff/<endpoint>/ — see openapi.yaml, 259 paths).
 * Columns use the serializer field names from the OpenAPI schema;
 * create fields list the serializer's required fields (verified
 * against the live backend 2026-12-09); nothing here invents an
 * endpoint shape. Status changes go through the guarded
 * POST …/transition/ action (maker-checker enforced server-side);
 * detail actions call the §34.2 action endpoints.
 */
import type { ReactNode } from "react";

export type Row = Record<string, unknown>;

export interface Column {
  key: string;
  label: string;
  /** Render a cell; defaults to fmtCell(value). */
  render?: (row: Row) => ReactNode;
  money?: boolean;
}

export interface LookupSpec {
  /** e.g. "/staff/regions/" */
  endpoint: string;
  /** Label for the option; defaults to name/title/code/email. */
  label?: (row: Row) => string;
}

export interface FormField {
  name: string;
  label: string;
  type: "text" | "number" | "date" | "select" | "textarea" | "lookup";
  options?: { value: string; label: string }[];
  /** Dynamic options loaded from a staff list endpoint. */
  lookup?: LookupSpec;
  /** Preselect the signed-in staff user (officer, assignee, chair…). */
  defaultCurrentUser?: boolean;
  required?: boolean;
}

/** A POST action on one record, rendered in the detail drawer. */
export interface DetailAction {
  label: string;
  /** POST path for the record, e.g. (id) => `/staff/journals/${id}/post/` */
  path: (row: Row) => string;
  /** Optional confirm text (window.confirm). */
  confirm?: string;
  /** Extra inputs collected in the drawer before posting. */
  prompt?: FormField[];
  /** Fixed body merged under the prompt values. */
  body?: Record<string, unknown>;
  showWhen?: (row: Row) => boolean;
  success?: string;
  /** Small note under the button (e.g. maker-checker). */
  hint?: string;
}

export interface ResourceDef {
  slug: string;
  title: string;
  subtitle: string;
  /** e.g. "/staff/youths/" */
  endpoint: string;
  columns: Column[];
  createFields: FormField[];
  statusOptions?: string[];
  /** No create form, no status change, no delete (e.g. audit log). */
  readOnly?: boolean;
  /** Hide the trailing Status column (resource has no status field). */
  hideStatusColumn?: boolean;
  /** Actions in the detail drawer (guarded transitions excluded). */
  detailActions?: DetailAction[];
}

const text = (name: string, label: string, required = false): FormField => ({ name, label, type: "text", required });
const num = (name: string, label: string, required = false): FormField => ({ name, label, type: "number", required });
const date = (name: string, label: string, required = false): FormField => ({ name, label, type: "date", required });
const sel = (name: string, label: string, values: string[], required = false): FormField => ({
  name, label, type: "select", required, options: values.map((v) => ({ value: v, label: v.replace(/_/g, " ") })),
});
const lk = (name: string, label: string, endpoint: string, extra: Partial<FormField> = {}): FormField =>
  ({ name, label, type: "lookup", lookup: { endpoint }, required: true, ...extra });

export const REGIONS = "/staff/regions/";
export const SEASONS = "/staff/seasons/";
export const CROPS = "/staff/crops/";
export const SITES = "/staff/sites/";
export const STORES = "/staff/stores/";
export const GROUPS = "/staff/groups/";
export const YOUTHS = "/staff/youths/";
export const PARTIES = "/staff/parties/";
export const PROJECTS = "/staff/projects/";
export const SEASON_CROPS = "/staff/season-crops/";
export const PLOTS = "/staff/plots/";
export const PLOT_ALLOCATIONS = "/staff/plot-allocations/";
export const PURCHASE_ORDERS = "/staff/purchase-orders/";
export const STAFF_USERS = "/staff/staff-users/";
export const ACC_PERIODS = "/staff/accounting-periods/";

const mk = (row: Row) => row.status === "computed";
const makerChecker = "Maker-checker: the person who created this record cannot approve it — a second staff member must approve.";

export const RESOURCES: Record<string, ResourceDef> = {
  projects: {
    slug: "projects", title: "Projects", subtitle: "The grant project and its regions.",
    endpoint: PROJECTS,
    columns: [{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "start_date", label: "Starts" }, { key: "end_date", label: "Ends" }],
    createFields: [text("name", "Name", true), text("code", "Code", true), date("start_date", "Starts", true), date("end_date", "Ends", true)],
    hideStatusColumn: true,
  },
  regions: {
    slug: "regions", title: "Regions", subtitle: "Project regions (counties) — youths, groups and land are scoped to a region.",
    endpoint: REGIONS,
    columns: [{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "county", label: "County" }, { key: "is_active", label: "Active" }],
    createFields: [text("name", "Name", true), text("code", "Code", true), text("county", "County"), lk("project", "Project", PROJECTS)],
    hideStatusColumn: true,
  },
  seasons: {
    slug: "seasons", title: "Seasons", subtitle: "Growing seasons for the project.",
    endpoint: SEASONS,
    columns: [{ key: "name", label: "Name" }, { key: "status", label: "Status" }, { key: "starts_on", label: "Starts" }, { key: "ends_on", label: "Ends" }],
    createFields: [text("name", "Name", true), date("starts_on", "Starts on", true), date("ends_on", "Ends on", true), lk("project", "Project", PROJECTS)],
    statusOptions: ["planned", "active", "closed"],
  },
  crops: {
    slug: "crops", title: "Crops", subtitle: "Crops grown in each season per region.",
    endpoint: CROPS,
    columns: [{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "unit", label: "Unit" }, { key: "is_active", label: "Active" }],
    createFields: [text("name", "Name", true), text("code", "Code", true), text("unit", "Unit")],
    hideStatusColumn: true,
  },
  sites: {
    slug: "sites", title: "Sites", subtitle: "Collection sites, stores and meeting points.",
    endpoint: SITES,
    columns: [{ key: "name", label: "Name" }, { key: "site_type", label: "Type" }, { key: "address", label: "Address" }, { key: "is_active", label: "Active" }],
    createFields: [text("name", "Name", true), text("site_type", "Site type"), text("address", "Address"), lk("region", "Region", REGIONS)],
    hideStatusColumn: true,
  },
  stores: {
    slug: "stores", title: "Stores", subtitle: "Input stores per site and region.",
    endpoint: STORES,
    columns: [{ key: "name", label: "Name" }],
    createFields: [text("name", "Name", true), lk("site", "Site", SITES), lk("region", "Region", REGIONS), lk("storekeeper", "Storekeeper", STAFF_USERS, { required: false })],
    hideStatusColumn: true,
  },
  "goods-receipts": {
    slug: "goods-receipts", title: "Goods receipts", subtitle: "Supplier deliveries received into a store.",
    endpoint: "/staff/goods-receipts/",
    columns: [{ key: "delivery_note_ref", label: "Delivery note" }, { key: "status", label: "Status" }, { key: "received_on", label: "Received" }],
    createFields: [lk("order", "Purchase order", PURCHASE_ORDERS), lk("store", "Store", STORES), lk("received_by", "Received by", STAFF_USERS, { defaultCurrentUser: true }), text("delivery_note_ref", "Delivery note ref")],
    statusOptions: ["received"],
  },
  youths: {
    slug: "youths", title: "Youths", subtitle: "Registered youths, eligibility and lifecycle status.",
    endpoint: "/staff/youths/",
    columns: [
      { key: "code", label: "Code" },
      { key: "first_name", label: "First name" },
      { key: "last_name", label: "Last name" },
      { key: "phone_e164", label: "Phone" },
      { key: "status", label: "Status" },
      { key: "registered_on", label: "Registered" },
    ],
    createFields: [text("first_name", "First name", true), text("last_name", "Last name", true), text("phone_e164", "Phone (E.164)", true), lk("region", "Region", REGIONS), sel("gender", "Gender", ["female", "male", "other"]), text("village", "Village"), text("ward", "Ward"), date("date_of_birth", "Date of birth")],
    statusOptions: ["registered", "screened", "eligible", "ineligible", "trained", "grouped", "allocated", "active", "harvested", "settled", "exited"],
  },
  groups: {
    slug: "groups", title: "Groups", subtitle: "Youth groups of about 10 per region (configurable).",
    endpoint: "/staff/groups/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "status", label: "Status" }, { key: "target_size", label: "Target size" },
      { key: "formed_on", label: "Formed" },
    ],
    createFields: [text("name", "Group name", true), lk("region", "Region", REGIONS), num("target_size", "Target size"), text("meeting_point", "Meeting point"), date("formed_on", "Formed on")],
    statusOptions: ["forming", "active", "suspended", "closed"],
  },
  parties: {
    slug: "parties", title: "Registers — donors, landowners, suppliers, buyers",
    subtitle: "External parties have no login; staff manage them as records.",
    endpoint: "/staff/parties/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "party_type", label: "Type" }, { key: "contact_person", label: "Contact" },
      { key: "phone_e164", label: "Phone" },
    ],
    createFields: [text("name", "Name", true), sel("party_type", "Type", ["donor", "landowner", "supplier", "buyer", "consultant", "partner"], true), text("contact_person", "Contact person"), text("phone_e164", "Phone"), text("email", "Email")],
  },
  "training-events": {
    slug: "training-events", title: "Training & TOT", subtitle: "Training of trainers and youth training events.",
    endpoint: "/staff/training-events/",
    columns: [
      { key: "title", label: "Title" }, { key: "training_type", label: "Type" },
      { key: "cohort_label", label: "Cohort" }, { key: "status", label: "Status" },
      { key: "starts_on", label: "Starts" }, { key: "ends_on", label: "Ends" },
    ],
    createFields: [text("title", "Title", true), sel("training_type", "Type", ["tot", "youth", "refresher", "other"], true), lk("region", "Region", REGIONS), text("cohort_label", "Cohort"), date("starts_on", "Starts on", true), date("ends_on", "Ends on", true), num("capacity", "Capacity")],
    statusOptions: ["planned", "ongoing", "completed", "cancelled"],
    detailActions: [{
      label: "Mark complete", path: (r) => `/staff/training-events/${r.id}/complete/`,
      showWhen: (r) => r.status === "ongoing",
      confirm: "Mark this training complete? Attendance is checked against the completion rule in config.",
      success: "Training marked complete.",
    }],
  },
  parcels: {
    slug: "parcels", title: "Land parcels", subtitle: "Identified parcels before leasing.",
    endpoint: "/staff/parcels/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "area_ha", label: "Area (ha)" }, { key: "status", label: "Status" },
      { key: "water_access", label: "Water" },
    ],
    createFields: [text("code", "Code", true), text("name", "Parcel name"), num("area_ha", "Area (ha)", true), lk("region", "Region", REGIONS), lk("landowner", "Landowner", PARTIES), sel("water_access", "Water access", ["irrigated", "rain_fed", "none"]), text("soil_notes", "Soil notes")],
    statusOptions: ["identified", "available", "leased", "unavailable"],
  },
  leases: {
    slug: "leases", title: "Leases", subtitle: "Land leases with signer, payer and rent basis (config).",
    endpoint: "/staff/leases/",
    columns: [
      { key: "code", label: "Code" }, { key: "signer_type", label: "Signer" },
      { key: "payer_type", label: "Payer" }, { key: "rent_basis", label: "Rent basis" },
      { key: "total_rent", label: "Total rent", money: true },
      { key: "status", label: "Status" }, { key: "starts_on", label: "Starts" }, { key: "ends_on", label: "Ends" },
    ],
    createFields: [text("code", "Code", true), lk("parcel", "Parcel", "/staff/parcels/"), lk("region", "Region", REGIONS), sel("signer_type", "Signer", ["project", "group", "youth"]), sel("payer_type", "Payer", ["project", "group", "youth"]), sel("rent_basis", "Rent basis", ["per_acre", "per_hectare", "flat"]), num("rent_rate", "Rent rate"), date("starts_on", "Starts on", true), date("ends_on", "Ends on", true)],
    statusOptions: ["identified", "negotiated", "approved", "signed", "active", "expired", "terminated"],
  },
  plots: {
    slug: "plots", title: "Plots", subtitle: "Plots carved from parcels and allocated to groups.",
    endpoint: "/staff/plots/",
    columns: [
      { key: "code", label: "Code" }, { key: "area_ha", label: "Area (ha)" },
      { key: "status", label: "Status" },
    ],
    createFields: [text("code", "Plot code", true), num("area_ha", "Area (ha)", true), lk("parcel", "Parcel", "/staff/parcels/"), lk("region", "Region", REGIONS)],
    statusOptions: ["available", "allocated", "fallow", "retired"],
  },
  "plot-allocations": {
    slug: "plot-allocations", title: "Plot allocations", subtitle: "Which group/youth farms which plot, and how much.",
    endpoint: "/staff/plot-allocations/",
    columns: [
      { key: "allocated_area_ha", label: "Area (ha)" }, { key: "status", label: "Status" },
      { key: "allocated_on", label: "Allocated" }, { key: "released_on", label: "Released" },
    ],
    createFields: [num("allocated_area_ha", "Allocated area (ha)", true), lk("plot", "Plot", PLOTS), lk("season_crop", "Season crop", SEASON_CROPS), lk("region", "Region", REGIONS), date("allocated_on", "Allocated on")],
    statusOptions: ["active", "released", "completed"],
  },
  "input-items": {
    slug: "input-items", title: "Input catalogue", subtitle: "Seeds, fertiliser, pesticide and tools.",
    endpoint: "/staff/input-items/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "category", label: "Category" }, { key: "unit", label: "Unit" },
      { key: "pack_size", label: "Pack size" },
    ],
    createFields: [text("code", "Code", true), text("name", "Name", true), sel("category", "Category", ["seed", "fertiliser", "pesticide", "tool", "other"], true), text("unit", "Unit")],
  },
  "purchase-orders": {
    slug: "purchase-orders", title: "Purchase orders", subtitle: "Input procurement from suppliers.",
    endpoint: "/staff/purchase-orders/",
    columns: [
      { key: "code", label: "Code" }, { key: "total_amount", label: "Total", money: true },
      { key: "status", label: "Status" }, { key: "ordered_on", label: "Ordered" },
      { key: "expected_on", label: "Expected" },
    ],
    createFields: [text("code", "Code", true), lk("supplier", "Supplier", PARTIES), lk("region", "Region", REGIONS), num("total_amount", "Total amount"), date("ordered_on", "Ordered on"), date("expected_on", "Expected on")],
    statusOptions: ["draft", "approved", "sent", "partially_received", "received", "cancelled"],
  },
  distributions: {
    slug: "distributions", title: "Input distributions", subtitle: "Inputs issued to groups, with acknowledgement.",
    endpoint: "/staff/distributions/",
    columns: [
      { key: "code", label: "Code" }, { key: "status", label: "Status" },
      { key: "recovery_mode", label: "Recovery" }, { key: "planned_on", label: "Planned" },
      { key: "issued_on", label: "Issued" },
    ],
    createFields: [text("code", "Code", true), lk("region", "Region", REGIONS), lk("season_crop", "Season crop", SEASON_CROPS), lk("plot_allocation", "Plot allocation", PLOT_ALLOCATIONS), lk("store", "Store", STORES), sel("recovery_mode", "Recovery mode", ["grant", "loan", "deduction"]), date("planned_on", "Planned on")],
    statusOptions: ["planned", "approved", "issued", "acknowledged", "reconciled", "cancelled"],
    detailActions: [
      {
        label: "Issue", path: (r) => `/staff/distributions/${r.id}/issue/`,
        showWhen: (r) => r.status === "planned" || r.status === "approved",
        confirm: "Issue this distribution? Stock and issue gates are checked server-side; insufficient stock blocks the issue.",
        success: "Distribution issued.",
      },
      {
        label: "Acknowledge receipt", path: (r) => `/staff/distributions/${r.id}/acknowledge/`,
        showWhen: (r) => r.status === "issued",
        prompt: [sel("method", "Method", ["in_person", "phone", "sms", "other"], true), text("name", "Acknowledged by (name)", true)],
        success: "Receipt acknowledged.",
      },
    ],
  },
  "form-definitions": {
    slug: "form-definitions", title: "Reporting forms", subtitle: "Kobo-style form builder: fields, versions, languages.",
    endpoint: "/staff/form-definitions/",
    columns: [
      { key: "slug", label: "Slug" }, { key: "title_en", label: "Title (EN)" },
      { key: "title_sw", label: "Title (SW)" }, { key: "purpose", label: "Purpose" },
    ],
    createFields: [text("slug", "Slug", true), text("title_en", "Title (English)", true), text("title_sw", "Title (Kiswahili)"), sel("purpose", "Purpose", ["crop_report", "field_visit", "attendance", "harvest", "other"], true)],
    hideStatusColumn: true,
  },
  obligations: {
    slug: "obligations", title: "Reporting obligations", subtitle: "Who must report what, by when — frequency is config.",
    endpoint: "/staff/obligations/",
    columns: [
      { key: "due_date", label: "Due" }, { key: "grace_until", label: "Grace until" },
      { key: "status", label: "Status" }, { key: "reminder_count", label: "Reminders" },
    ],
    createFields: [date("due_date", "Due date", true), date("grace_until", "Grace until", true), lk("assignment", "Form assignment", "/staff/form-assignments/"), lk("region", "Region", REGIONS)],
    statusOptions: ["upcoming", "due", "overdue", "submitted", "accepted", "waived"],
  },
  submissions: {
    slug: "submissions", title: "Crop reports — review queue", subtitle: "Youth submissions with text and photo evidence; accept or query.",
    endpoint: "/staff/submissions/",
    columns: [
      { key: "channel", label: "Channel" }, { key: "status", label: "Status" },
      { key: "observed_on", label: "Observed" }, { key: "received_at", label: "Received" },
      { key: "query_message", label: "Query" },
    ],
    createFields: [],
    statusOptions: ["draft", "queued", "received", "received_media_pending", "accepted", "queried", "superseded"],
    detailActions: [
      {
        label: "Accept", path: (r) => `/staff/submissions/${r.id}/accept/`,
        showWhen: (r) => r.status === "received" || r.status === "received_media_pending",
        confirm: "Accept this submission? It counts toward the reporting obligation.",
        success: "Submission accepted.",
      },
      {
        label: "Query — ask youth to fix and resend", path: (r) => `/staff/submissions/${r.id}/query/`,
        showWhen: (r) => r.status === "received" || r.status === "received_media_pending",
        prompt: [{ name: "query_message", label: "What is wrong / what to fix", type: "textarea", required: true }],
        success: "Submission queried — the youth is asked to fix and resend.",
      },
    ],
  },
  "field-visits": {
    slug: "field-visits", title: "Field visits", subtitle: "Officer visits to groups and plots.",
    endpoint: "/staff/field-visits/",
    columns: [
      { key: "code", label: "Code" }, { key: "visit_type", label: "Type" },
      { key: "status", label: "Status" }, { key: "planned_on", label: "Planned" },
      { key: "visited_at", label: "Visited" },
    ],
    createFields: [text("code", "Code", true), sel("visit_type", "Visit type", ["routine", "follow_up", "verification", "harvest"]), lk("region", "Region", REGIONS), lk("officer", "Officer", STAFF_USERS, { defaultCurrentUser: true }), date("planned_on", "Planned on", true), { name: "findings", label: "Findings", type: "textarea" }],
    statusOptions: ["planned", "done", "missed", "cancelled"],
  },
  issues: {
    slug: "issues", title: "Issues & interventions", subtitle: "Pests, disease, water, inputs, land and group issues.",
    endpoint: "/staff/issues/",
    columns: [
      { key: "category", label: "Category" }, { key: "severity", label: "Severity" },
      { key: "status", label: "Status" }, { key: "due_date", label: "Due" },
    ],
    createFields: [sel("category", "Category", ["pest", "disease", "water", "input", "land", "group", "other"], true), sel("severity", "Severity", ["low", "medium", "high", "critical"]), lk("region", "Region", REGIONS), lk("owner", "Owner", STAFF_USERS, { defaultCurrentUser: true }), { name: "description", label: "Description", type: "textarea", required: true }, date("due_date", "Due date")],
    statusOptions: ["open", "in_progress", "resolved", "closed"],
    detailActions: [
      {
        label: "Resolve", path: (r) => `/staff/issues/${r.id}/resolve/`,
        showWhen: (r) => r.status === "open" || r.status === "in_progress",
        prompt: [{ name: "resolution", label: "Resolution", type: "textarea", required: true }],
        success: "Issue resolved.",
      },
      {
        label: "Escalate", path: (r) => `/staff/issues/${r.id}/escalate/`,
        showWhen: (r) => r.status === "open" || r.status === "in_progress",
        prompt: [
          { name: "action_taken", label: "Action taken", type: "textarea", required: true },
          num("cost", "Cost (KES)"), date("follow_up_on", "Follow up on"),
        ],
        success: "Issue escalated — an intervention was recorded.",
      },
    ],
  },
  "harvest-lots": {
    slug: "harvest-lots", title: "Harvest lots", subtitle: "Collected harvest, graded and aggregated.",
    endpoint: "/staff/harvest-lots/",
    columns: [
      { key: "code", label: "Code" }, { key: "gross_weight_kg", label: "Gross (kg)" },
      { key: "moisture_pct", label: "Moisture %" }, { key: "status", label: "Status" },
      { key: "collected_on", label: "Collected" },
    ],
    createFields: [text("code", "Code", true), num("gross_weight_kg", "Gross weight (kg)", true), num("moisture_pct", "Moisture %"), date("collected_on", "Collected on", true), lk("region", "Region", REGIONS), lk("season_crop", "Season crop", SEASON_CROPS), lk("plot_allocation", "Plot allocation", PLOT_ALLOCATIONS), lk("received_by", "Received by", STAFF_USERS, { defaultCurrentUser: true })],
    statusOptions: ["collected", "graded", "aggregated", "sold", "settled", "rejected"],
    detailActions: [{
      label: "Grade lot", path: (r) => `/staff/harvest-lots/${r.id}/grade/`,
      showWhen: (r) => r.status === "collected",
      prompt: [
        sel("grade", "Grade", ["A", "B", "C", "reject"], true),
        num("net_weight_kg", "Net weight (kg)", true), num("deduction_weight_kg", "Deduction weight (kg)"),
        { name: "notes", label: "Notes", type: "textarea" },
      ],
      success: "Lot graded.",
    }],
  },
  aggregations: {
    slug: "aggregations", title: "Aggregations", subtitle: "Harvest lots bulked per season crop for sale.",
    endpoint: "/staff/aggregations/",
    columns: [
      { key: "code", label: "Code" }, { key: "total_net_weight_kg", label: "Net (kg)" },
      { key: "status", label: "Status" },
    ],
    createFields: [text("code", "Code", true), lk("season_crop", "Season crop", SEASON_CROPS), lk("region", "Region", REGIONS)],
    statusOptions: ["open", "sold", "closed"],
    detailActions: [{
      label: "Sell aggregation", path: (r) => `/staff/aggregations/${r.id}/sell/`,
      showWhen: (r) => r.status === "open",
      prompt: [
        lk("buyer_id", "Buyer", PARTIES),
        num("price_per_kg", "Price per kg (KES)", true), date("sold_on", "Sold on"),
      ],
      confirm: "Sell this aggregation? A sale is created and its lots move to sold.",
      success: "Aggregation sold.",
    }],
  },
  sales: {
    slug: "sales", title: "Sales", subtitle: "Harvest sales to buyers (normally created by selling an aggregation).",
    endpoint: "/staff/sales/",
    columns: [
      { key: "code", label: "Code" }, { key: "quantity_kg", label: "Qty (kg)" },
      { key: "price_per_kg", label: "Price/kg", money: true },
      { key: "gross_amount", label: "Gross", money: true },
      { key: "status", label: "Status" }, { key: "sold_on", label: "Sold" },
    ],
    createFields: [text("code", "Code", true), lk("buyer", "Buyer", PARTIES), lk("region", "Region", REGIONS), num("quantity_kg", "Quantity (kg)", true), num("price_per_kg", "Price per kg (KES)", true), num("gross_amount", "Gross amount (KES)", true), date("sold_on", "Sold on", true), text("invoice_ref", "Invoice ref")],
    statusOptions: ["draft", "confirmed", "paid", "cancelled"],
  },
  settlements: {
    slug: "settlements", title: "Settlements", subtitle: "Computed splits from harvest lots — Decimal, auditable.",
    endpoint: "/staff/settlements/",
    columns: [
      { key: "code", label: "Code" }, { key: "gross_amount", label: "Gross", money: true },
      { key: "total_deductions", label: "Deductions", money: true },
      { key: "net_payable", label: "Net payable", money: true },
      { key: "status", label: "Status" }, { key: "computed_at", label: "Computed" },
    ],
    createFields: [],
    statusOptions: ["draft", "computed", "approved", "paid", "reversed"],
    detailActions: [{
      label: "Approve settlement", path: (r) => `/staff/settlements/${r.id}/approve/`,
      showWhen: mk,
      confirm: "Approve this computed settlement? Payment instructions are created for every member. Maker-checker applies: the person who computed it cannot approve it.",
      hint: makerChecker,
      success: "Settlement approved — payment instructions created.",
    }],
  },
  "payment-batches": {
    slug: "payment-batches", title: "Payment batches", subtitle: "Batches of payment instructions sent together (one region).",
    endpoint: "/staff/payment-batches/",
    columns: [
      { key: "code", label: "Code" }, { key: "total_amount", label: "Total", money: true },
      { key: "status", label: "Status" },
    ],
    createFields: [text("code", "Code", true), lk("region", "Region", REGIONS)],
    statusOptions: ["draft", "approved", "sent", "confirmed", "cancelled"],
  },
  payments: {
    slug: "payments", title: "Payments", subtitle: "M-Pesa B2C payment instructions to youths and parties.",
    endpoint: "/staff/payments/",
    columns: [
      { key: "code", label: "Code" }, { key: "payee_type", label: "Payee" },
      { key: "amount", label: "Amount", money: true }, { key: "method", label: "Method" },
      { key: "status", label: "Status" }, { key: "sent_at", label: "Sent" },
    ],
    createFields: [sel("payee_type", "Payee type", ["youth", "group", "landowner", "supplier", "staff", "other"], true), num("amount", "Amount (KES)", true), sel("method", "Method", ["mpesa_b2c", "bank", "cash"]), lk("region", "Region", REGIONS), lk("youth", "Youth", YOUTHS, { required: false }), lk("group", "Group", GROUPS, { required: false }), lk("party", "Party", PARTIES, { required: false })],
    statusOptions: ["draft", "approved", "sent", "confirmed", "failed", "reversed", "cancelled"],
    detailActions: [
      {
        label: "Approve", path: (r) => `/staff/payments/${r.id}/approve/`,
        showWhen: (r) => r.status === "draft",
        hint: makerChecker,
        success: "Payment approved.",
      },
      {
        label: "Send (M-Pesa B2C)", path: (r) => `/staff/payments/${r.id}/send/`,
        showWhen: (r) => r.status === "approved",
        confirm: "Send this payment? M-Pesa runs in mock mode until live Daraja credentials are configured — no real money moves in mock mode.",
        success: "Payment sent.",
      },
      {
        label: "Reverse", path: (r) => `/staff/payments/${r.id}/reverse/`,
        showWhen: (r) => r.status === "sent" || r.status === "confirmed",
        prompt: [{ name: "reason", label: "Reason for reversal", type: "textarea", required: true }],
        confirm: "Reverse this payment? A reversal instruction is created; the original is never edited.",
        success: "Payment reversed.",
      },
    ],
  },
  accounts: {
    slug: "accounts", title: "Chart of accounts", subtitle: "Double-entry ledger accounts.",
    endpoint: "/staff/accounts/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "account_type", label: "Type" },
    ],
    createFields: [text("code", "Code", true), text("name", "Name", true), sel("account_type", "Type", ["asset", "liability", "equity", "income", "expense"], true)],
    hideStatusColumn: true,
  },
  "accounting-periods": {
    slug: "accounting-periods", title: "Accounting periods", subtitle: "Monthly periods; closed periods accept no new postings.",
    endpoint: ACC_PERIODS,
    columns: [
      { key: "year", label: "Year" }, { key: "month", label: "Month" },
      { key: "status", label: "Status" }, { key: "closed_at", label: "Closed" },
    ],
    createFields: [num("year", "Year", true), num("month", "Month (1–12)", true)],
    statusOptions: ["open", "closing", "closed"],
    detailActions: [{
      label: "Close period", path: (r) => `/staff/accounting-periods/${r.id}/close/`,
      showWhen: (r) => r.status === "open" || r.status === "closing",
      confirm: "Close this period? Draft journal entries block closing, and a closed period accepts no new postings.",
      success: "Period closed.",
    }],
  },
  journals: {
    slug: "journals", title: "Journal entries", subtitle: "Balanced debit/credit postings; settled entries are never edited.",
    endpoint: "/staff/journals/",
    columns: [
      { key: "code", label: "Code" }, { key: "entry_date", label: "Date" },
      { key: "description", label: "Description" },
      { key: "total_debit", label: "Debit", money: true },
      { key: "total_credit", label: "Credit", money: true },
      { key: "status", label: "Status" },
    ],
    createFields: [text("code", "Code", true), date("entry_date", "Entry date", true), text("description", "Description", true), lk("period", "Accounting period", ACC_PERIODS)],
    statusOptions: ["draft", "posted", "reversed"],
    detailActions: [
      {
        label: "Post journal", path: (r) => `/staff/journals/${r.id}/post/`,
        showWhen: (r) => r.status === "draft",
        confirm: "Post this journal? It must have lines and balance (debit = credit), and its period must be open.",
        success: "Journal posted.",
      },
      {
        label: "Reverse journal", path: (r) => `/staff/journals/${r.id}/reverse/`,
        showWhen: (r) => r.status === "posted",
        confirm: "Reverse this journal? A reversal entry is created; the posted entry is never edited.",
        success: "Journal reversed.",
      },
    ],
  },
  budgets: {
    slug: "budgets", title: "Budgets", subtitle: "Grant budgets by fund and season.",
    endpoint: "/staff/budgets/",
    columns: [
      { key: "name", label: "Name" }, { key: "status", label: "Status" },
    ],
    createFields: [text("name", "Budget name", true)],
    statusOptions: ["draft", "approved", "revised", "closed"],
  },
  tasks: {
    slug: "tasks", title: "Tasks", subtitle: "Workplan tasks with owner, due date and priority.",
    endpoint: "/staff/tasks/",
    columns: [
      { key: "title", label: "Title" }, { key: "priority", label: "Priority" },
      { key: "status", label: "Status" }, { key: "due_date", label: "Due" },
    ],
    createFields: [text("title", "Title", true), lk("assignee", "Assignee", STAFF_USERS, { defaultCurrentUser: true }), sel("priority", "Priority", ["low", "normal", "high", "urgent"]), date("due_date", "Due date"), { name: "description", label: "Description", type: "textarea" }],
    statusOptions: ["todo", "in_progress", "blocked", "done", "cancelled"],
  },
  "workplan-items": {
    slug: "workplan-items", title: "Workplan items", subtitle: "Planned work with baselines, owner and % complete (design §14).",
    endpoint: "/staff/workplan-items/",
    columns: [
      { key: "title", label: "Title" }, { key: "status", label: "Status" },
      { key: "planned_start", label: "Planned start" }, { key: "planned_end", label: "Planned end" },
      { key: "percent_complete", label: "% complete" },
    ],
    createFields: [text("title", "Title", true), lk("owner", "Owner", STAFF_USERS, { defaultCurrentUser: true }), date("planned_start", "Planned start", true), date("planned_end", "Planned end", true), lk("region", "Region", REGIONS, { required: false })],
    statusOptions: ["not_started", "in_progress", "blocked", "done", "cancelled"],
  },
  meetings: {
    slug: "meetings", title: "Meetings", subtitle: "Project meetings with agenda and minutes.",
    endpoint: "/staff/meetings/",
    columns: [
      { key: "title", label: "Title" }, { key: "held_at", label: "Held at" },
    ],
    createFields: [text("title", "Title", true), date("held_at", "Held at", true), lk("chair", "Chair", STAFF_USERS, { defaultCurrentUser: true }), lk("region", "Region", REGIONS, { required: false }), { name: "agenda", label: "Agenda", type: "textarea" }],
    hideStatusColumn: true,
  },
  "calendar-events": {
    slug: "calendar-events", title: "Calendar events", subtitle: "Training, planting, distribution, harvest, reports.",
    endpoint: "/staff/calendar-events/",
    columns: [
      { key: "title", label: "Title" }, { key: "event_type", label: "Type" },
      { key: "starts_at", label: "Starts" }, { key: "ends_at", label: "Ends" },
    ],
    createFields: [text("title", "Title", true), sel("event_type", "Type", ["training", "planting", "distribution", "visit", "lease", "harvest", "payment", "meeting", "report_due", "deadline", "other"], true), date("starts_at", "Starts", true), date("ends_at", "Ends", true)],
    hideStatusColumn: true,
  },
  milestones: {
    slug: "milestones", title: "Milestones", subtitle: "Project milestones with evidence and due dates.",
    endpoint: "/staff/milestones/",
    columns: [
      { key: "title", label: "Title" }, { key: "due_date", label: "Due" },
      { key: "status", label: "Status" }, { key: "achieved_at", label: "Achieved" },
    ],
    createFields: [text("title", "Title", true), date("due_date", "Due date", true)],
    statusOptions: ["upcoming", "achieved", "missed"],
  },
  risks: {
    slug: "risks", title: "Risks", subtitle: "Risk register: likelihood, impact, mitigation.",
    endpoint: "/staff/risks/",
    columns: [
      { key: "title", label: "Title" }, { key: "category", label: "Category" },
      { key: "status", label: "Status" }, { key: "review_date", label: "Review" },
    ],
    createFields: [text("title", "Title", true), lk("owner", "Owner", STAFF_USERS, { defaultCurrentUser: true }), text("category", "Category"), { name: "mitigation", label: "Mitigation", type: "textarea" }, date("review_date", "Review date")],
    statusOptions: ["open", "monitoring", "closed", "occurred"],
  },
  "report-drafts": {
    slug: "report-drafts", title: "Report drafts", subtitle: "AI-assisted donor/management drafts — human sign-off before sending.",
    endpoint: "/staff/report-drafts/",
    columns: [
      { key: "report_type", label: "Type" }, { key: "status", label: "Status" },
      { key: "period_start", label: "Period from" }, { key: "period_end", label: "Period to" },
      { key: "ai_model", label: "AI model" }, { key: "signed_off_at", label: "Signed off" },
    ],
    // Drafts are created via POST /staff/report-drafts/generate/ (the
    // generate form on the reports page), not plain POST create.
    createFields: [],
    statusOptions: ["draft", "in_review", "signed_off", "sent"],
    detailActions: [
      {
        label: "Sign off", path: (r) => `/staff/report-drafts/${r.id}/sign-off/`,
        showWhen: (r) => r.status === "draft" || r.status === "in_review",
        confirm: "Sign off this draft? You are the named human approving figures the system computed and a narrative the AI drafted. Nothing is sent yet.",
        success: "Report signed off.",
      },
      {
        label: "Send", path: (r) => `/staff/report-drafts/${r.id}/send/`,
        showWhen: (r) => r.status === "signed_off",
        confirm: "Send this signed-off report? Sending is recorded with who sent it and when.",
        success: "Report sent.",
      },
    ],
  },
  "config-settings": {
    slug: "config-settings", title: "Configuration settings", subtitle: "Versioned, effective-dated policy — not code.",
    endpoint: "/staff/config-settings/",
    columns: [
      { key: "key", label: "Key" }, { key: "value_type", label: "Value type" },
      { key: "description", label: "Description" },
    ],
    createFields: [text("key", "Key", true), sel("value_type", "Value type", ["int", "decimal", "bool", "string", "enum", "formula", "json"], true), text("description", "Description")],
    hideStatusColumn: true,
  },
  "config-versions": {
    slug: "config-versions", title: "Configuration versions", subtitle: "Draft → approve → activate, with rule snapshots.",
    endpoint: "/staff/config-versions/",
    columns: [
      { key: "scope_type", label: "Scope" }, { key: "status", label: "Status" },
      { key: "effective_from", label: "Effective from" }, { key: "effective_to", label: "Effective to" },
    ],
    createFields: [lk("setting", "Setting", "/staff/config-settings/"), sel("scope_type", "Scope", ["project", "region", "season_crop", "group"]), text("value", "Value", true), date("effective_from", "Effective from", true), { name: "reason", label: "Reason", type: "textarea" }],
    statusOptions: ["draft", "pending_approval", "approved", "superseded", "rejected"],
    detailActions: [{
      label: "Approve version", path: (r) => `/staff/config-versions/${r.id}/approve/`,
      showWhen: (r) => r.status === "draft" || r.status === "pending_approval",
      confirm: "Approve this config version? It becomes the effective rule for its scope from its effective date.",
      hint: makerChecker,
      success: "Config version approved.",
    }],
  },
  approvals: {
    slug: "approvals", title: "Approvals inbox", subtitle: "Second-person approvals requested by the system (maker-checker).",
    endpoint: "/staff/approvals/",
    columns: [
      { key: "subject_type", label: "Subject" }, { key: "action", label: "Action" },
      { key: "status", label: "Status" }, { key: "requested_at", label: "Requested" },
    ],
    // Approval requests are created by the system/services, never directly.
    createFields: [],
    statusOptions: ["pending", "approved", "rejected", "expired"],
    detailActions: [
      {
        label: "Approve", path: (r) => `/staff/approvals/${r.id}/decide/`,
        body: { decision: "approved" },
        showWhen: (r) => r.status === "pending",
        prompt: [{ name: "reason", label: "Reason (optional)", type: "textarea" }],
        confirm: "Approve this request? Maker-checker applies: you cannot decide a request you made yourself.",
        hint: makerChecker,
        success: "Approval granted.",
      },
      {
        label: "Reject", path: (r) => `/staff/approvals/${r.id}/decide/`,
        body: { decision: "rejected" },
        showWhen: (r) => r.status === "pending",
        prompt: [{ name: "reason", label: "Reason for rejection", type: "textarea", required: true }],
        success: "Approval rejected.",
      },
    ],
  },
  "audit-logs": {
    slug: "audit-logs", title: "Audit log", subtitle: "Append-only record of who did what, when. Read-only.",
    endpoint: "/staff/audit-logs/",
    columns: [
      { key: "action", label: "Action" }, { key: "actor_type", label: "Actor type" },
      { key: "entity_type", label: "Entity" }, { key: "created_at", label: "When" },
      { key: "ip", label: "IP" },
    ],
    createFields: [],
    readOnly: true,
    hideStatusColumn: true,
  },
  "staff-users": {
    slug: "staff-users", title: "Staff users", subtitle: "Back-office accounts (project staff only).",
    endpoint: STAFF_USERS,
    columns: [
      { key: "email", label: "Email" }, { key: "username", label: "Username" },
      { key: "first_name", label: "First name" }, { key: "last_name", label: "Last name" },
      { key: "job_title", label: "Job title" }, { key: "is_active", label: "Active" },
    ],
    createFields: [text("email", "Email", true), text("username", "Username", true), text("first_name", "First name"), text("last_name", "Last name"), text("job_title", "Job title"), text("phone_e164", "Phone (E.164)")],
    hideStatusColumn: true,
  },
};

export const NAV: { section: string; items: { href: string; label: string; roles?: string[] }[] }[] = [
  { section: "Overview", items: [
    { href: "/", label: "PM cockpit" },
    { href: "/calendar", label: "Calendar" },
    { href: "/projects", label: "Workplan & Gantt" },
  ]},
  { section: "People", items: [
    { href: "/youths", label: "Youths" },
    { href: "/groups", label: "Groups" },
    { href: "/training", label: "Training & TOT" },
    { href: "/registers", label: "Registers (donors, landowners…)" },
  ]},
  { section: "Reference", items: [
    { href: "/reference", label: "Regions, seasons, crops, sites" },
    { href: "/inputs/stores", label: "Stores & goods receipts" },
  ]},
  { section: "Field", items: [
    { href: "/land", label: "Land & leases" },
    { href: "/inputs", label: "Inputs & stock" },
    { href: "/forms", label: "Reporting forms" },
    { href: "/submissions", label: "Crop reports — review" },
    { href: "/obligations", label: "Reporting obligations" },
    { href: "/fieldwork", label: "Field visits & issues" },
  ]},
  { section: "Harvest & money", items: [
    { href: "/harvest", label: "Harvest lots, aggregation, sales" },
    { href: "/settlements", label: "Settlements" },
    { href: "/payments", label: "Payments (M-Pesa)" },
    { href: "/payments/batches", label: "Payment batches" },
    { href: "/accounting", label: "Accounting & budgets" },
  ]},
  { section: "Project", items: [
    { href: "/projects/tasks", label: "Tasks" },
    { href: "/projects/workplan", label: "Workplan items" },
    { href: "/projects/milestones", label: "Milestones" },
    { href: "/projects/risks", label: "Risks" },
    { href: "/meetings", label: "Meetings" },
    { href: "/reports", label: "M&E & donor reports" },
    { href: "/config", label: "Configuration & rules" },
    { href: "/approvals", label: "Approvals inbox" },
    { href: "/audit", label: "Audit log" },
    { href: "/sync-health", label: "Sync health" },
    { href: "/admin/users", label: "Staff & access" },
  ]},
];
