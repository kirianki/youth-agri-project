"use client";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { fmtCell, fmtMoney } from "../lib/format";
import type { Row } from "../lib/resources";

/* ---------- Toasts ---------- */
interface Toast { id: number; kind: "success" | "error" | "info"; message: string; }
const ToastCtx = createContext<{ push: (kind: Toast["kind"], message: string) => void } | null>(null);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const push = useCallback((kind: Toast["kind"], message: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, kind, message }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 6000);
  }, []);
  const value = useMemo(() => ({ push }), [push]);
  return (
    <ToastCtx.Provider value={value}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`rounded-lg px-4 py-3 text-sm text-white shadow-lg ${t.kind === "error" ? "bg-red-700" : t.kind === "success" ? "bg-emerald-700" : "bg-slate-800"}`}>
            {t.message}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export function useToast() {
  const ctx = useContext(ToastCtx);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}

/* ---------- Small pieces ---------- */
export function Spinner() {
  return <div className="flex items-center gap-2 py-8 text-sm text-slate-500"><span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-slate-700" />Loading…</div>;
}

export function EmptyState({ title, action }: { title: string; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center">
      <p className="text-sm font-medium text-slate-700">{title}</p>
      <p className="mt-1 text-sm text-slate-500">No records match the current filters.</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 px-6 py-6" role="alert">
      <p className="text-sm font-medium text-red-800">Could not load data</p>
      <p className="mt-1 text-sm text-red-700">{message}</p>
      {onRetry && <button type="button" onClick={onRetry} className="mt-3 rounded-md bg-red-700 px-3 py-1.5 text-sm text-white hover:bg-red-800">Retry</button>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}

const STATUS_STYLES: Record<string, string> = {
  active: "bg-emerald-100 text-emerald-800", accepted: "bg-emerald-100 text-emerald-800",
  approved: "bg-emerald-100 text-emerald-800", paid: "bg-emerald-100 text-emerald-800",
  confirmed: "bg-emerald-100 text-emerald-800", posted: "bg-emerald-100 text-emerald-800",
  signed_off: "bg-emerald-100 text-emerald-800", done: "bg-emerald-100 text-emerald-800",
  achieved: "bg-emerald-100 text-emerald-800", received: "bg-emerald-100 text-emerald-800",
  overdue: "bg-red-100 text-red-800", rejected: "bg-red-100 text-red-800",
  failed: "bg-red-100 text-red-800", missed: "bg-red-100 text-red-800",
  due: "bg-amber-100 text-amber-800", blocked: "bg-amber-100 text-amber-800",
  queried: "bg-amber-100 text-amber-800", pending_approval: "bg-amber-100 text-amber-800",
  in_review: "bg-amber-100 text-amber-800", in_progress: "bg-sky-100 text-sky-800",
  draft: "bg-slate-100 text-slate-700",
};

export function StatusBadge({ value }: { value: unknown }) {
  const s = String(value ?? "—");
  const cls = STATUS_STYLES[s] ?? "bg-slate-100 text-slate-700";
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>{s.replace(/_/g, " ")}</span>;
}

export function StatCard({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function cellValue(row: Row, key: string, money?: boolean): ReactNode {
  const v = row[key];
  if (key === "status") return <StatusBadge value={v} />;
  if (money) return fmtMoney(v as string | number | null | undefined);
  return fmtCell(v);
}

export const btnPrimary = "rounded-md bg-[#020B1E] px-3 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50";
export const btnSecondary = "rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50";
export const inputCls = "w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none focus:ring-1 focus:ring-sky-600";
export const labelCls = "mb-1 block text-xs font-medium text-slate-600";
