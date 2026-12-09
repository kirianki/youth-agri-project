/**
 * DEMO DATA ONLY. Used when NEXT_PUBLIC_DEMO_MODE=true so the UI can be
 * explored without a running Django backend. Every demo screen shows a
 * "Demo data" banner. Never used in live mode.
 */
import type { ListParams, Paginated, PmDashboard, StaffUser } from "./api";

export const DEMO_USER: StaffUser = {
  id: 1, email: "pm.demo@example.org", username: "demo-pm",
  first_name: "Demo", last_name: "Project Manager", phone_e164: "+254700000000",
  job_title: "Project Manager", is_active: true,
} as StaffUser;

const STATUSES: Record<string, string[]> = {
  youths: ["registered", "screened", "eligible", "trained", "grouped", "active"],
  groups: ["forming", "active", "suspended", "closed"],
  leases: ["identified", "negotiated", "approved", "signed", "active"],
  settlements: ["draft", "computed", "approved", "paid"],
  payments: ["draft", "approved", "sent", "confirmed"],
  journals: ["draft", "posted", "reversed"],
  submissions: ["received", "accepted", "queried"],
  obligations: ["upcoming", "due", "overdue", "submitted", "accepted"],
  tasks: ["todo", "in_progress", "blocked", "done"],
  risks: ["open", "monitoring", "closed"],
  milestones: ["upcoming", "achieved", "missed"],
  "report-drafts": ["draft", "in_review", "signed_off", "sent"],
  distributions: ["planned", "approved", "issued", "acknowledged"],
  "training-events": ["planned", "ongoing", "completed"],
  "purchase-orders": ["draft", "approved", "sent", "received"],
  budgets: ["draft", "approved", "revised", "closed"],
  issues: ["open", "in_progress", "resolved"],
  "field-visits": ["planned", "done", "missed"],
  "harvest-lots": ["collected", "graded", "aggregated", "sold", "settled"],
  regions: ["active"], seasons: ["planned", "active", "closed"], crops: ["active"],
  sites: ["active"], stores: ["active"], "goods-receipts": ["received"],
  aggregations: ["open", "sold", "closed"], sales: ["draft", "confirmed", "paid"],
  "workplan-items": ["not_started", "in_progress", "blocked", "done"],
  meetings: ["active"], approvals: ["pending", "approved", "rejected"],
  "audit-logs": ["active"], "staff-users": ["active"], "payment-batches": ["draft", "approved", "sent"],
  "accounting-periods": ["open", "closing", "closed"], projects: ["active"],
  "season-crops": ["active"], "form-assignments": ["active"],
  "calendar-events": ["training", "planting", "distribution", "harvest", "report_due"],
};

function slug(endpoint: string): string {
  return endpoint.replace("/staff/", "").replace(/\/$/, "");
}

function rowFor(endpoint: string, i: number): Record<string, unknown> {
  const s = slug(endpoint);
  const statuses = STATUSES[s] ?? ["active"];
  const today = new Date();
  const d = new Date(today.getTime() + (i - 3) * 86400000).toISOString().slice(0, 10);
  const base: Record<string, unknown> = {
    id: `demo-${s}-${i}`,
    code: `${s.slice(0, 3).toUpperCase()}-${String(1000 + i)}`,
    name: `Demo ${s.replace(/-/g, " ")} ${i}`,
    title: `Demo ${s.replace(/-/g, " ")} ${i}`,
    first_name: ["Amina", "Brian", "Chebet", "David", "Faith", "George"][i % 6],
    last_name: ["Kamau", "Otieno", "Wanjiku", "Mwangi", "Achieng", "Njoroge"][i % 6],
    phone_e164: `+2547${String(10000000 + i * 137)}`,
    email: `demo.user${i}@example.org`,
    county: ["Nakuru", "Kiambu", "Machakos"][i % 3],
    season: `demo-season-${(i % 3) + 1}`,
    crop: `demo-crop-${(i % 3) + 1}`,
    season_crop: `demo-season-crop-${(i % 3) + 1}`,
    region: `demo-region-${(i % 3) + 1}`,
    status: statuses[i % statuses.length],
    created_at: new Date(today.getTime() - i * 86400000).toISOString(),
    updated_at: new Date().toISOString(),
    version: 1,
    due_date: d, starts_on: d, ends_on: d, collected_on: d, ordered_on: d,
    starts_at: new Date(today.getTime() + i * 86400000).toISOString(),
    gross_amount: String(40000 + i * 2500), total_deductions: String(7000 + i * 100),
    net_payable: String(33000 + i * 2400), amount: String(3300 + i * 100),
    gross_weight_kg: String(800 + i * 40), total_debit: String(40000), total_credit: String(40000),
    area_ha: String(2 + i * 0.5), total_rent: String(15000 + i * 500),
    event_type: STATUSES["calendar-events"][i % 5],
    report_type: "donor", period_start: d, period_end: d,
    key: `demo.setting.${i}`, value_type: "string",
    priority: ["low", "normal", "high"][i % 3],
    severity: ["low", "medium", "high"][i % 3],
    category: "seed", unit: "kg",
  };
  return base;
}

export async function mockList<T>(endpoint: string, params: ListParams = {}): Promise<Paginated<T>> {
  const page = params.page ?? 1;
  const pageSize = params.page_size ?? 25;
  let rows = Array.from({ length: 12 }, (_, i) => rowFor(endpoint, i + 1));
  if (params.search) {
    const q = params.search.toLowerCase();
    rows = rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q));
  }
  if (params.status) rows = rows.filter((r) => r.status === params.status);
  const start = (page - 1) * pageSize;
  return { count: rows.length, next: null, previous: null, results: rows.slice(start, start + pageSize) as T[] };
}

export async function mockGet<T>(endpoint: string, id: string): Promise<T> {
  const rows = Array.from({ length: 12 }, (_, i) => rowFor(endpoint, i + 1));
  return (rows.find((r) => r.id === id) ?? rows[0]) as T;
}

export async function mockCreate<T>(endpoint: string, body: Record<string, unknown>): Promise<T> {
  return { id: `demo-${slug(endpoint)}-new`, code: "DEMO-NEW", created_at: new Date().toISOString(), updated_at: new Date().toISOString(), version: 1, status: "draft", ...body } as T;
}

export async function mockPatch<T>(endpoint: string, id: string, body: Record<string, unknown>): Promise<T> {
  const existing = await mockGet<Record<string, unknown>>(endpoint, id);
  return { ...existing, ...body, version: ((existing.version as number) ?? 1) + 1 } as T;
}

/** Demo stand-in for POST action endpoints (transitions, approve, post…). */
export async function mockAction<T>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  void path; void body;
  return { id: "demo-action-result", status: "approved", updated_at: new Date().toISOString(), version: 2 } as T;
}

export function mockSyncHealth(): import("./api").SyncHealth {
  return {
    unprocessed_outbox_events: 0,
    recent_sync_batches: [],
    failed_payments: 0,
    failed_payment_ids: [],
    last_obligation_sweep_at: new Date().toISOString(),
  };
}

export function mockPmDashboard(): PmDashboard {
  const today = new Date();
  return {
    next_report_due: Array.from({ length: 5 }, (_, i) => ({
      id: `demo-obligation-${i + 1}`,
      due_date: new Date(today.getTime() + (i - 1) * 86400000).toISOString().slice(0, 10),
      status: i === 0 ? "overdue" : "due",
      region_id: `demo-region-${(i % 3) + 1}`,
    })),
    overdue_obligations: 3,
    tasks_due_this_week: 7,
    blocked_tasks: 1,
    open_risks: 4,
    upcoming_events: Array.from({ length: 4 }, (_, i) => ({
      id: `demo-event-${i + 1}`,
      title: ["TOT cohort 2", "Input distribution — Region 1", "Harvest collection", "Donor report due"][i],
      event_type: ["training", "distribution", "harvest", "report_due"][i],
      starts_at: new Date(today.getTime() + (i + 1) * 86400000).toISOString(),
    })),
  };
}
