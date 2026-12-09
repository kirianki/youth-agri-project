/**
 * Resource catalogue for the staff back office.
 * Every entry maps one UI list page to one real Django endpoint
 * (GET /api/v1/staff/<endpoint>/ — see openapi.yaml, 62 paths).
 * Columns use the serializer field names from the OpenAPI schema;
 * nothing here invents an endpoint shape.
 *
 * BACKEND GAPS (see README): there are no staff endpoints for regions,
 * seasons, crops, sites, stores, goods receipts, aggregations, sales,
 * workplan items, approvals, audit or sync-health, and no staff-user
 * list endpoint — those pages show an honest "not yet in the API" state.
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

export interface FormField {
  name: string;
  label: string;
  type: "text" | "number" | "date" | "select" | "textarea";
  options?: { value: string; label: string }[];
  required?: boolean;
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
}

const text = (name: string, label: string, required = false): FormField => ({ name, label, type: "text", required });
const num = (name: string, label: string): FormField => ({ name, label, type: "number" });
const date = (name: string, label: string): FormField => ({ name, label, type: "date" });
const sel = (name: string, label: string, values: string[]): FormField => ({
  name, label, type: "select", options: values.map((v) => ({ value: v, label: v.replace(/_/g, " ") })),
});

export const RESOURCES: Record<string, ResourceDef> = {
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
    createFields: [text("first_name", "First name", true), text("last_name", "Last name", true), text("phone_e164", "Phone (E.164)", true), sel("gender", "Gender", ["female", "male", "other"]), text("village", "Village"), text("ward", "Ward"), date("date_of_birth", "Date of birth")],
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
    createFields: [text("name", "Group name", true), num("target_size", "Target size"), text("meeting_point", "Meeting point"), date("formed_on", "Formed on")],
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
    createFields: [text("name", "Name", true), sel("party_type", "Type", ["donor", "landowner", "supplier", "buyer", "consultant", "partner"]), text("contact_person", "Contact person"), text("phone_e164", "Phone"), text("email", "Email")],
  },
  "training-events": {
    slug: "training-events", title: "Training & TOT", subtitle: "Training of trainers and youth training events.",
    endpoint: "/staff/training-events/",
    columns: [
      { key: "title", label: "Title" }, { key: "training_type", label: "Type" },
      { key: "cohort_label", label: "Cohort" }, { key: "status", label: "Status" },
      { key: "starts_on", label: "Starts" }, { key: "ends_on", label: "Ends" },
    ],
    createFields: [text("title", "Title", true), sel("training_type", "Type", ["tot", "youth", "refresher", "other"]), text("cohort_label", "Cohort"), date("starts_on", "Starts on"), date("ends_on", "Ends on"), num("capacity", "Capacity")],
    statusOptions: ["planned", "ongoing", "completed", "cancelled"],
  },
  parcels: {
    slug: "parcels", title: "Land parcels", subtitle: "Identified parcels before leasing.",
    endpoint: "/staff/parcels/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "area_ha", label: "Area (ha)" }, { key: "status", label: "Status" },
      { key: "water_access", label: "Water" },
    ],
    createFields: [text("name", "Parcel name", true), num("area_ha", "Area (ha)"), sel("water_access", "Water access", ["irrigated", "rain_fed", "none"]), text("soil_notes", "Soil notes")],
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
    createFields: [sel("signer_type", "Signer", ["project", "group", "youth"]), sel("payer_type", "Payer", ["project", "group", "youth"]), sel("rent_basis", "Rent basis", ["per_acre", "per_hectare", "flat"]), num("rent_rate", "Rent rate"), date("starts_on", "Starts on"), date("ends_on", "Ends on")],
    statusOptions: ["identified", "negotiated", "approved", "signed", "active", "expired", "terminated"],
  },
  plots: {
    slug: "plots", title: "Plots", subtitle: "Plots carved from parcels and allocated to groups.",
    endpoint: "/staff/plots/",
    columns: [
      { key: "code", label: "Code" }, { key: "area_ha", label: "Area (ha)" },
      { key: "status", label: "Status" },
    ],
    createFields: [text("code", "Plot code", true), num("area_ha", "Area (ha)")],
    statusOptions: ["available", "allocated", "fallow", "retired"],
  },
  "plot-allocations": {
    slug: "plot-allocations", title: "Plot allocations", subtitle: "Which group/youth farms which plot, and how much.",
    endpoint: "/staff/plot-allocations/",
    columns: [
      { key: "allocated_area_ha", label: "Area (ha)" }, { key: "status", label: "Status" },
      { key: "allocated_on", label: "Allocated" }, { key: "released_on", label: "Released" },
    ],
    createFields: [num("allocated_area_ha", "Allocated area (ha)", ), date("allocated_on", "Allocated on")],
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
    createFields: [text("name", "Name", true), sel("category", "Category", ["seed", "fertiliser", "pesticide", "tool", "other"]), text("unit", "Unit"), text("code", "Code")],
  },
  "purchase-orders": {
    slug: "purchase-orders", title: "Purchase orders", subtitle: "Input procurement from suppliers.",
    endpoint: "/staff/purchase-orders/",
    columns: [
      { key: "code", label: "Code" }, { key: "total_amount", label: "Total", money: true },
      { key: "status", label: "Status" }, { key: "ordered_on", label: "Ordered" },
      { key: "expected_on", label: "Expected" },
    ],
    createFields: [num("total_amount", "Total amount"), date("ordered_on", "Ordered on"), date("expected_on", "Expected on")],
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
    createFields: [sel("recovery_mode", "Recovery mode", ["grant", "loan", "deduction"]), date("planned_on", "Planned on")],
    statusOptions: ["planned", "approved", "issued", "acknowledged", "reconciled", "cancelled"],
  },
  "form-definitions": {
    slug: "form-definitions", title: "Reporting forms", subtitle: "Kobo-style form builder: fields, versions, languages.",
    endpoint: "/staff/form-definitions/",
    columns: [
      { key: "slug", label: "Slug" }, { key: "title_en", label: "Title (EN)" },
      { key: "title_sw", label: "Title (SW)" }, { key: "purpose", label: "Purpose" },
    ],
    createFields: [text("slug", "Slug", true), text("title_en", "Title (English)", true), text("title_sw", "Title (Kiswahili)"), sel("purpose", "Purpose", ["crop_report", "field_visit", "attendance", "harvest", "other"])],
  },
  obligations: {
    slug: "obligations", title: "Reporting obligations", subtitle: "Who must report what, by when — frequency is config.",
    endpoint: "/staff/obligations/",
    columns: [
      { key: "due_date", label: "Due" }, { key: "grace_until", label: "Grace until" },
      { key: "status", label: "Status" }, { key: "reminder_count", label: "Reminders" },
    ],
    createFields: [date("due_date", "Due date", ), date("grace_until", "Grace until")],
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
  },
  "field-visits": {
    slug: "field-visits", title: "Field visits", subtitle: "Officer visits to groups and plots.",
    endpoint: "/staff/field-visits/",
    columns: [
      { key: "code", label: "Code" }, { key: "visit_type", label: "Type" },
      { key: "status", label: "Status" }, { key: "planned_on", label: "Planned" },
      { key: "visited_at", label: "Visited" },
    ],
    createFields: [sel("visit_type", "Visit type", ["routine", "follow_up", "verification", "harvest"]), date("planned_on", "Planned on"), { name: "findings", label: "Findings", type: "textarea" }],
    statusOptions: ["planned", "done", "missed", "cancelled"],
  },
  issues: {
    slug: "issues", title: "Issues & interventions", subtitle: "Pests, disease, water, inputs, land and group issues.",
    endpoint: "/staff/issues/",
    columns: [
      { key: "category", label: "Category" }, { key: "severity", label: "Severity" },
      { key: "status", label: "Status" }, { key: "due_date", label: "Due" },
    ],
    createFields: [sel("category", "Category", ["pest", "disease", "water", "input", "land", "group", "other"]), sel("severity", "Severity", ["low", "medium", "high", "critical"]), { name: "description", label: "Description", type: "textarea" }, date("due_date", "Due date")],
    statusOptions: ["open", "in_progress", "resolved", "closed"],
  },
  "harvest-lots": {
    slug: "harvest-lots", title: "Harvest lots", subtitle: "Collected harvest, graded and aggregated.",
    endpoint: "/staff/harvest-lots/",
    columns: [
      { key: "code", label: "Code" }, { key: "gross_weight_kg", label: "Gross (kg)" },
      { key: "moisture_pct", label: "Moisture %" }, { key: "status", label: "Status" },
      { key: "collected_on", label: "Collected" },
    ],
    createFields: [num("gross_weight_kg", "Gross weight (kg)"), num("moisture_pct", "Moisture %"), date("collected_on", "Collected on")],
    statusOptions: ["collected", "graded", "aggregated", "sold", "settled", "rejected"],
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
  },
  payments: {
    slug: "payments", title: "Payments", subtitle: "M-Pesa B2C payment instructions to youths and parties.",
    endpoint: "/staff/payments/",
    columns: [
      { key: "code", label: "Code" }, { key: "payee_type", label: "Payee" },
      { key: "amount", label: "Amount", money: true }, { key: "method", label: "Method" },
      { key: "status", label: "Status" }, { key: "sent_at", label: "Sent" },
    ],
    createFields: [sel("payee_type", "Payee type", ["youth", "group", "landowner", "supplier", "staff", "other"]), num("amount", "Amount (KES)"), sel("method", "Method", ["mpesa_b2c", "bank", "cash"])],
    statusOptions: ["draft", "approved", "sent", "confirmed", "failed", "reversed", "cancelled"],
  },
  accounts: {
    slug: "accounts", title: "Chart of accounts", subtitle: "Double-entry ledger accounts.",
    endpoint: "/staff/accounts/",
    columns: [
      { key: "code", label: "Code" }, { key: "name", label: "Name" },
      { key: "account_type", label: "Type" },
    ],
    createFields: [text("code", "Code", true), text("name", "Name", true), sel("account_type", "Type", ["asset", "liability", "equity", "income", "expense"])],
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
    createFields: [date("entry_date", "Entry date"), text("description", "Description", true)],
    statusOptions: ["draft", "posted", "reversed"],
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
    createFields: [text("title", "Title", true), sel("priority", "Priority", ["low", "normal", "high", "urgent"]), date("due_date", "Due date"), { name: "description", label: "Description", type: "textarea" }],
    statusOptions: ["todo", "in_progress", "blocked", "done", "cancelled"],
  },
  "calendar-events": {
    slug: "calendar-events", title: "Calendar events", subtitle: "Training, planting, distribution, harvest, reports.",
    endpoint: "/staff/calendar-events/",
    columns: [
      { key: "title", label: "Title" }, { key: "event_type", label: "Type" },
      { key: "starts_at", label: "Starts" }, { key: "ends_at", label: "Ends" },
    ],
    createFields: [text("title", "Title", true), sel("event_type", "Type", ["training", "planting", "distribution", "visit", "lease", "harvest", "payment", "meeting", "report_due", "deadline", "other"]), date("starts_at", "Starts"), date("ends_at", "Ends")],
  },
  milestones: {
    slug: "milestones", title: "Milestones", subtitle: "Project milestones with evidence and due dates.",
    endpoint: "/staff/milestones/",
    columns: [
      { key: "title", label: "Title" }, { key: "due_date", label: "Due" },
      { key: "status", label: "Status" }, { key: "achieved_at", label: "Achieved" },
    ],
    createFields: [text("title", "Title", true), date("due_date", "Due date")],
    statusOptions: ["upcoming", "achieved", "missed"],
  },
  risks: {
    slug: "risks", title: "Risks", subtitle: "Risk register: likelihood, impact, mitigation.",
    endpoint: "/staff/risks/",
    columns: [
      { key: "title", label: "Title" }, { key: "category", label: "Category" },
      { key: "status", label: "Status" }, { key: "review_date", label: "Review" },
    ],
    createFields: [text("title", "Title", true), text("category", "Category"), { name: "mitigation", label: "Mitigation", type: "textarea" }, date("review_date", "Review date")],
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
    createFields: [sel("report_type", "Type", ["donor", "management", "region", "season", "financial"]), date("period_start", "Period from"), date("period_end", "Period to")],
    statusOptions: ["draft", "in_review", "signed_off", "sent"],
  },
  "config-settings": {
    slug: "config-settings", title: "Configuration settings", subtitle: "Versioned, effective-dated policy — not code.",
    endpoint: "/staff/config-settings/",
    columns: [
      { key: "key", label: "Key" }, { key: "value_type", label: "Value type" },
      { key: "description", label: "Description" },
    ],
    createFields: [text("key", "Key", true), sel("value_type", "Value type", ["int", "decimal", "bool", "string", "enum", "formula", "json"]), text("description", "Description")],
  },
  "config-versions": {
    slug: "config-versions", title: "Configuration versions", subtitle: "Draft → approve → activate, with rule snapshots.",
    endpoint: "/staff/config-versions/",
    columns: [
      { key: "scope_type", label: "Scope" }, { key: "status", label: "Status" },
      { key: "effective_from", label: "Effective from" }, { key: "effective_to", label: "Effective to" },
    ],
    createFields: [sel("scope_type", "Scope", ["project", "region", "season_crop", "group"]), date("effective_from", "Effective from"), { name: "reason", label: "Reason", type: "textarea" }],
    statusOptions: ["draft", "pending_approval", "approved", "superseded", "rejected"],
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
  { section: "Field", items: [
    { href: "/land", label: "Land & leases" },
    { href: "/inputs", label: "Inputs & stock" },
    { href: "/forms", label: "Reporting forms" },
    { href: "/submissions", label: "Crop reports — review" },
    { href: "/obligations", label: "Reporting obligations" },
    { href: "/fieldwork", label: "Field visits & issues" },
  ]},
  { section: "Harvest & money", items: [
    { href: "/harvest", label: "Harvest lots" },
    { href: "/settlements", label: "Settlements" },
    { href: "/payments", label: "Payments (M-Pesa)" },
    { href: "/accounting", label: "Accounting & budgets" },
  ]},
  { section: "Project", items: [
    { href: "/projects/tasks", label: "Tasks" },
    { href: "/projects/milestones", label: "Milestones" },
    { href: "/projects/risks", label: "Risks" },
    { href: "/reports", label: "M&E & donor reports" },
    { href: "/config", label: "Configuration & rules" },
    { href: "/admin/users", label: "Staff & access" },
  ]},
];
