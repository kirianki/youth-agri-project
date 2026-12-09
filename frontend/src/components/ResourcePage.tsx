"use client";
/**
 * Generic staff list page: search + status/region/season filters, paginated
 * table, create form, detail drawer with status change (PATCH incl. version)
 * and soft delete. Driven by a ResourceDef from src/lib/resources.ts.
 * The API — not this UI — enforces roles, scopes and maker-checker.
 */
import { useCallback, useEffect, useEffectEvent, useState, type FormEvent } from "react";
import { ApiError, createResource, deleteResource, listResource, patchResource, type Paginated } from "../lib/api";
import { fmtCell } from "../lib/format";
import type { ResourceDef, Row } from "../lib/resources";
import { btnPrimary, btnSecondary, cellValue, EmptyState, ErrorState, inputCls, labelCls, PageHeader, Spinner, StatusBadge, useToast } from "./ui";

export default function ResourcePage({ resource, extraActions }: { resource: ResourceDef; extraActions?: React.ReactNode }) {
  const toast = useToast();
  const [data, setData] = useState<Paginated<Row> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [region, setRegion] = useState("");
  const [season, setSeason] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [selected, setSelected] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const res = await listResource<Row>(resource.endpoint, { page, search, status, region, season });
      setData(res);
    } catch (e) {
      setError(e instanceof ApiError ? `${e.message} (${e.code})` : "Network error — is the Django backend running?");
    } finally { setLoading(false); }
  }, [resource.endpoint, page, search, status, region, season]);

  const loadOnMount = useEffectEvent(() => { void load(); });
  // Data fetch on mount / filter change is intentional here (client-side list).
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { loadOnMount(); }, []);

  const totalPages = data ? Math.max(1, Math.ceil(data.count / 25)) : 1;

  async function onCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const body: Record<string, unknown> = {};
    for (const f of resource.createFields) {
      const v = fd.get(f.name);
      if (v === "" || v === null) continue;
      body[f.name] = f.type === "number" ? Number(v) : String(v);
    }
    setBusy(true);
    try {
      await createResource(resource.endpoint, body);
      toast.push("success", "Created.");
      setShowCreate(false);
      await load();
    } catch (err) {
      toast.push("error", err instanceof ApiError ? err.message : "Create failed.");
    } finally { setBusy(false); }
  }

  async function onStatusChange(newStatus: string) {
    if (!selected) return;
    setBusy(true);
    try {
      const updated = await patchResource<Row>(resource.endpoint, String(selected.id), { status: newStatus, version: selected.version });
      setSelected(updated);
      toast.push("success", `Status changed to ${newStatus}.`);
      await load();
    } catch (err) {
      toast.push("error", err instanceof ApiError ? err.message : "Status change failed.");
    } finally { setBusy(false); }
  }

  async function onDelete() {
    if (!selected) return;
    if (!window.confirm("Soft-delete this record? It stays in the audit trail.")) return;
    setBusy(true);
    try {
      await deleteResource(resource.endpoint, String(selected.id));
      setSelected(null);
      toast.push("success", "Deleted.");
      await load();
    } catch (err) {
      toast.push("error", err instanceof ApiError ? err.message : "Delete failed.");
    } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader
        title={resource.title}
        subtitle={resource.subtitle}
        actions={<>
          {extraActions}
          {resource.createFields.length > 0 && (
            <button type="button" className={btnPrimary} onClick={() => setShowCreate((s) => !s)}>
              {showCreate ? "Close form" : `New ${resource.title.slice(0, -1)}`}
            </button>
          )}
        </>}
      />

      {showCreate && (
        <form onSubmit={onCreate} className="mb-5 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-3 text-sm font-semibold text-slate-800">New record</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {resource.createFields.map((f) => (
              <div key={f.name}>
                <label className={labelCls} htmlFor={`new-${f.name}`}>{f.label}{f.required ? " *" : ""}</label>
                {f.type === "select" ? (
                  <select id={`new-${f.name}`} name={f.name} required={f.required} className={inputCls} defaultValue="">
                    <option value="">—</option>
                    {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                ) : f.type === "textarea" ? (
                  <textarea id={`new-${f.name}`} name={f.name} required={f.required} className={inputCls} rows={2} />
                ) : (
                  <input id={`new-${f.name}`} name={f.name} type={f.type} required={f.required} className={inputCls} />
                )}
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-slate-500">Creates send an Idempotency-Key header; money/stock creates are maker-checked on the server.</p>
          <button type="submit" disabled={busy} className={`${btnPrimary} mt-3`}>{busy ? "Saving…" : "Save"}</button>
        </form>
      )}

      <div className="mb-4 flex flex-wrap gap-2">
        <input aria-label="Search" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} placeholder="Search…" className={`${inputCls} max-w-xs`} />
        {resource.statusOptions && (
          <select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className={`${inputCls} max-w-[180px]`}>
            <option value="">All statuses</option>
            {resource.statusOptions.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </select>
        )}
        <input aria-label="Filter by region ID" value={region} onChange={(e) => { setRegion(e.target.value); setPage(1); }} placeholder="Region ID" className={`${inputCls} max-w-[180px]`} title="Region filter — the backend has no /staff/regions/ list endpoint yet, so filter by region ID." />
        <input aria-label="Filter by season ID" value={season} onChange={(e) => { setSeason(e.target.value); setPage(1); }} placeholder="Season ID" className={`${inputCls} max-w-[180px]`} title="Season filter — the backend has no /staff/seasons/ list endpoint yet, so filter by season ID." />
      </div>

      {loading ? <Spinner /> : error ? (
        <ErrorState message={error} onRetry={() => void load()} />
      ) : !data || data.results.length === 0 ? (
        <EmptyState title={`No ${resource.title.toLowerCase()} yet`} />
      ) : (
        <>
          <p className="mb-2 text-xs text-slate-500">{data.count} record{data.count === 1 ? "" : "s"} · page {page} of {totalPages}</p>
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>{resource.columns.map((c) => <th key={c.key} className="px-4 py-3 font-medium">{c.label}</th>)}<th className="px-4 py-3 font-medium">Status</th></tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <tr key={String(row.id)} onClick={() => setSelected(row)} className="cursor-pointer border-t border-slate-100 hover:bg-sky-50">
                    {resource.columns.map((c) => (
                      <td key={c.key} className="px-4 py-3 text-slate-700">{cellValue(row, c.key, c.money)}</td>
                    ))}
                    <td className="px-4 py-3"><StatusBadge value={row.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center gap-2">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className={btnSecondary}>Previous</button>
            <span className="text-sm text-slate-600">Page {page} of {totalPages}</span>
            <button type="button" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className={btnSecondary}>Next</button>
          </div>
        </>
      )}

      {selected && (
        <div className="fixed inset-y-0 right-0 z-40 w-full max-w-md overflow-y-auto border-l border-slate-200 bg-white p-5 shadow-xl" role="dialog" aria-label="Record detail">
          <div className="flex items-start justify-between">
            <h2 className="text-lg font-semibold text-slate-900">Record detail</h2>
            <button type="button" onClick={() => setSelected(null)} className={btnSecondary} aria-label="Close detail">Close</button>
          </div>
          <dl className="mt-4 space-y-2 text-sm">
            {Object.entries(selected).filter(([, v]) => v !== null && typeof v !== "object").map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b border-slate-100 pb-2">
                <dt className="text-slate-500">{k.replace(/_/g, " ")}</dt>
                <dd className="text-right font-medium text-slate-800">{fmtCell(v)}</dd>
              </div>
            ))}
          </dl>
          {resource.statusOptions && (
            <div className="mt-4">
              <label className={labelCls} htmlFor="detail-status">Change status (PATCH, version-checked)</label>
              <select id="detail-status" className={inputCls} value={String(selected.status ?? "")} disabled={busy}
                onChange={(e) => { if (e.target.value) void onStatusChange(e.target.value); }}>
                <option value="">— keep —</option>
                {resource.statusOptions.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
              </select>
              <p className="mt-1 text-xs text-slate-500">A stale version returns 409 version_conflict; maker-checker is enforced server-side.</p>
            </div>
          )}
          <button type="button" onClick={() => void onDelete()} disabled={busy} className="mt-4 rounded-md bg-red-700 px-3 py-2 text-sm font-medium text-white hover:bg-red-800 disabled:opacity-50">
            Soft-delete
          </button>
        </div>
      )}
    </div>
  );
}
