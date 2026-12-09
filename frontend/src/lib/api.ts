/**
 * Typed API client for the Django backend (DRF, /api/v1).
 * Types come from src/lib/api-types.ts, generated from the backend's
 * OpenAPI schema (openapi.yaml) with openapi-typescript — regenerate with:
 *   npm run gen:types
 * Auth is Django session auth: requests are same-origin (the route-handler
 * proxy at src/app/api/[...path]/route.ts forwards /api/* to Django)
 * and send credentials.
 * CSRF: Django SessionAuthentication requires the csrftoken cookie on
 * unsafe methods; we read it and send X-CSRFToken.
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

export async function getResource<T>(endpoint: string, id: string): Promise<T> {
  if (DEMO_MODE) {
    const { mockGet } = await import("./mock");
    return mockGet<T>(endpoint, id);
  }
  return request<T>(`${endpoint}${id}/`);
}

export async function createResource<T>(endpoint: string, body: Record<string, unknown>): Promise<T> {
  if (DEMO_MODE) {
    const { mockCreate } = await import("./mock");
    return mockCreate<T>(endpoint, body);
  }
  return request<T>(endpoint, {
    method: "POST",
    body: JSON.stringify(body),
    idempotencyKey: typeof crypto !== "undefined" ? crypto.randomUUID() : undefined,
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
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export async function getMe(): Promise<StaffUser> {
  return request<StaffUser>("/auth/me/");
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
