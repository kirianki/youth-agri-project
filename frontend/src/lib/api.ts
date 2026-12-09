/**
 * Typed API client for the Django backend (DRF, /api/v1).
 * Types come from src/lib/api-types.ts, generated from the backend's
 * OpenAPI schema (openapi.yaml) with openapi-typescript — regenerate with:
 *   npm run gen:types
 * Auth is Django session auth: requests are same-origin (the route-handler
 * proxy at src/app/api/[...path]/route.ts forwards /api/* to Django)
 * and send credentials.
 * CSRF: Django SessionAuthentication requires the csrftoken cookie on
 * unsafe methods; we read it and send X-CSRFToken. The login response
 * itself sets the csrftoken cookie, so no bootstrap call is needed.
 */
import type { components } from "./api-types";

export type StaffUser = components["schemas"]["StaffUser"];

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export class ApiError extends Error {
  status: number;
  code: string;
  fields?: Record<string, string[]>;
  constructor(status: number, code: string, message: string, fields?: Record<string, string[]>) {
    super(message);
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
export const API_ORIGIN = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
/** Same-origin API prefix (proxied to Django by src/app/api/[...path]/route.ts). */
export const API_PREFIX = "/api/v1";

export function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
  return m ? decodeURIComponent(m[1]) : null;
}

export interface FetchOptions extends RequestInit {
  /** Idempotency-Key header — required by the backend for money/stock creates. */
  idempotencyKey?: string;
}

async function request<T>(path: string, init: FetchOptions = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const csrf = getCookie("csrftoken");
  if (csrf && init.method && !["GET", "HEAD", "OPTIONS"].includes(init.method)) {
    headers.set("X-CSRFToken", csrf);
  }
  if (init.idempotencyKey) headers.set("Idempotency-Key", init.idempotencyKey);
  const res = await fetch(`${API_PREFIX}${path}`, { ...init, headers, credentials: "include" });
  if (res.status === 204) return undefined as T;
  let body: unknown = null;
  try { body = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const err = (body as { error?: { code?: string; message?: string; fields?: Record<string, string[]> } } | null)?.error;
    throw new ApiError(res.status, err?.code ?? "http_error", err?.message ?? `Request failed (${res.status})`, err?.fields);
  }
  return body as T;
}

export interface ListParams {
  page?: number;
  page_size?: number;
  search?: string;
  status?: string;
  region?: string;
  season?: string;
  ordering?: string;
  [key: string]: string | number | undefined;
}

export function buildQuery(params: ListParams): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "" && v !== null) q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export async function listResource<T>(endpoint: string, params: ListParams = {}): Promise<Paginated<T>> {
  if (DEMO_MODE) {
    const { mockList } = await import("./mock");
    return mockList<T>(endpoint, params);
  }
  return request<Paginated<T>>(`${endpoint}${buildQuery({ page_size: 25, ...params })}`);
}

/** Small lookup list (regions, seasons, staff users…) for selects. */
export async function listLookup<T>(endpoint: string): Promise<T[]> {
  const res = await listResource<T>(endpoint, { page_size: 100 });
  return res.results;
}

export async function getResource<T>(endpoint: string, id: string): Promise<T> {
  if (DEMO_MODE) {
    const { mockGet } = await import("./mock");
    return mockGet<T>(endpoint, id);
  }
  return request<T>(`${endpoint}${id}/`);
}

/** Id of the signed-in staff user, set by AuthProvider after /auth/me/.
 *  Create forms use it for "current user" fields (officer, assignee,
 *  received_by, chair, owner) that the API requires on create. */
let currentUserId: string | number | null = null;
export function setCurrentUserId(id: string | number | null): void { currentUserId = id; }
export function getCurrentUserId(): string | number | null { return currentUserId; }

export async function createResource<T>(endpoint: string, body: Record<string, unknown>): Promise<T> {
  if (DEMO_MODE) {
    const { mockCreate } = await import("./mock");
    return mockCreate<T>(endpoint, body);
  }
  const key = typeof crypto !== "undefined" ? crypto.randomUUID() : undefined;
  const payload = { ...body };
  // POST /staff/payments/ validates `code` and `idempotency_key` as
  // required even though perform_create overwrites both (sequence code
  // + fresh UUID); send placeholders so validation passes.
  if (endpoint === "/staff/payments/") {
    if (!payload.code) payload.code = "PAY-NEW";
    if (!payload.idempotency_key && key) payload.idempotency_key = key;
  }
  return request<T>(endpoint, {
    method: "POST",
    body: JSON.stringify(payload),
    idempotencyKey: key,
  });
}

export async function patchResource<T>(endpoint: string, id: string, body: Record<string, unknown>): Promise<T> {
  if (DEMO_MODE) {
    const { mockPatch } = await import("./mock");
    return mockPatch<T>(endpoint, id, body);
  }
  return request<T>(`${endpoint}${id}/`, { method: "PATCH", body: JSON.stringify(body) });
}

export async function deleteResource(endpoint: string, id: string): Promise<void> {
  if (DEMO_MODE) return;
  await request<void>(`${endpoint}${id}/`, { method: "DELETE" });
}

export async function postAction<T>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  if (DEMO_MODE) {
    const { mockAction } = await import("./mock");
    return mockAction<T>(path, body);
  }
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}

/**
 * Guarded status transition: POST <endpoint><id>/transition/
 * {to_status, reason}. Enforces the backend's allowed-transition map
 * and maker-checker (403 maker_checker when the maker tries to approve
 * their own record). Falls back to a version-checked PATCH when the
 * viewset has no transitions (400 transition_not_supported).
 */
export async function transitionResource<T>(
  endpoint: string, id: string, toStatus: string, reason = "",
): Promise<T> {
  if (DEMO_MODE) {
    const { mockPatch } = await import("./mock");
    const existing = await mockPatch<Record<string, unknown>>(endpoint, id, {});
    return { ...existing, status: toStatus } as T;
  }
  try {
    return await postAction<T>(`${endpoint}${id}/transition/`, { to_status: toStatus, reason });
  } catch (err) {
    if (err instanceof ApiError && err.code === "transition_not_supported") {
      const current = await getResource<Record<string, unknown>>(endpoint, id);
      return patchResource<T>(endpoint, id, { status: toStatus, version: current.version });
    }
    throw err;
  }
}

export async function getMe(): Promise<StaffUser> {
  return request<StaffUser>("/auth/me/");
}

/* ------------------------------------------------------------------ */
/* Staff auth: POST /api/v1/auth/login/ (session + JWT, lockout, MFA)  */
/* ------------------------------------------------------------------ */

export interface LoginResult {
  mfa_required: boolean;
  mfa_token?: string;
  mfa_methods?: string[];
  user?: StaffUser;
  access?: string;
  refresh?: string;
}

/** In-memory JWT pair from login. The web app authenticates by session
 *  cookie; the pair is kept only so POST /auth/refresh/ (rotation +
 *  reuse detection) can be exercised. It is never persisted. */
let staffRefreshToken: string | null = null;
let staffAccessToken: string | null = null;
export function getStaffAccessToken(): string | null { return staffAccessToken; }

function storeLoginTokens(res: LoginResult): void {
  if (res.access) staffAccessToken = res.access;
  if (res.refresh) staffRefreshToken = res.refresh;
}

/** Staff sign-in with email + password. Returns mfa_required + mfa_token
 *  when the account has TOTP 2FA; otherwise the session is live and the
 *  user is returned. Throws ApiError with code account_locked (403,
 *  5 failures lock the account for 15 minutes), invalid_credentials
 *  (401) or throttled (429, 10/min). */
export async function loginStaff(email: string, password: string): Promise<LoginResult> {
  const res = await request<LoginResult>("/auth/login/", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if (!res.mfa_required) storeLoginTokens(res);
  return res;
}

/** Exchange a signed mfa_token + 6-digit TOTP code for a session + JWT. */
export async function verifyMfa(mfaToken: string, code: string): Promise<LoginResult> {
  const res = await request<LoginResult>("/auth/mfa/verify/", {
    method: "POST",
    body: JSON.stringify({ mfa_token: mfaToken, code }),
  });
  storeLoginTokens(res);
  return res;
}

/** Rotate the JWT refresh token (reuse-detected server-side). */
export async function refreshStaffJwt(): Promise<LoginResult> {
  if (!staffRefreshToken) throw new ApiError(401, "no_refresh_token", "No refresh token held in this session — sign in again.");
  const res = await request<LoginResult>("/auth/refresh/", {
    method: "POST",
    body: JSON.stringify({ refresh: staffRefreshToken }),
  });
  storeLoginTokens(res);
  return res;
}

/** Session logout + refresh-token blacklist. */
export async function logoutStaff(): Promise<void> {
  try {
    await request("/auth/logout/", {
      method: "POST",
      body: JSON.stringify(staffRefreshToken ? { refresh: staffRefreshToken } : {}),
    });
  } finally {
    staffRefreshToken = null;
    staffAccessToken = null;
  }
}

/** PM cockpit payload (GET /api/v1/staff/dashboard/pm/) — backend returns a
 *  plain object, not a schema-typed model; shape from apps/projects/services.py. */
export interface PmDashboard {
  next_report_due: { id: string; due_date: string; status: string; region_id: string | null }[];
  overdue_obligations: number;
  tasks_due_this_week: number;
  blocked_tasks: number;
  open_risks: number;
  upcoming_events: { id: string; title: string; event_type: string; starts_at: string }[];
}

export async function getPmDashboard(): Promise<PmDashboard> {
  if (DEMO_MODE) {
    const { mockPmDashboard } = await import("./mock");
    return mockPmDashboard();
  }
  return request<PmDashboard>("/staff/dashboard/pm/");
}

/** GET /api/v1/staff/sync-health/ — outbox backlog, recent sync batches,
 *  failed payments, last obligation-sweep time. */
export interface SyncHealth {
  unprocessed_outbox_events: number;
  recent_sync_batches: { id: string; received_at: string; item_count: number; accepted_count: number; rejected_count: number }[];
  failed_payments: number;
  failed_payment_ids: string[];
  last_obligation_sweep_at: string | null;
}

export async function getSyncHealth(): Promise<SyncHealth> {
  if (DEMO_MODE) {
    const { mockSyncHealth } = await import("./mock");
    return mockSyncHealth();
  }
  return request<SyncHealth>("/staff/sync-health/");
}
