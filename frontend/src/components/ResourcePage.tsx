"use client";
/**
 * Generic staff list page: search + status/region/season filters, paginated
 * table, create form, detail drawer with guarded status change (POST
 * …/transition/, maker-checker enforced server-side) and detail actions
 * (§34.2), and soft delete. Driven by a ResourceDef from src/lib/resources.ts.
 * The API — not this UI — enforces roles, scopes and maker-checker.
 * Lookup fields (region, season crop, staff user…) load their options
 * from the real staff list endpoints.
 */
import { useCallback, useEffect, useEffectEvent, useState, type FormEvent } from "react";
import { ApiError, createResource, deleteResource, getCurrentUserId, listLookup, listResource, postAction, transitionResource, type Paginated } from "../lib/api";
import { fmtCell } from "../lib/format";
import type { DetailAction, FormField, ResourceDef, Row } from "../lib/resources";
import { btnPrimary, btnSecondary, cellValue, EmptyState, ErrorState, inputCls, labelCls, PageHeader, Spinner, StatusBadge, useToast } from "./ui";

/** Readable label for a lookup option row. */
export function lookupLabel(row: Row): string {
  const name = row.name ?? row.title;
  if (typeof name === "string" && name) return row.code ? `${name} (${String(row.code)})` : name;
  if (typeof row.code === "string" && row.code) return row.code;
  if (typeof row.email === "string" && row.email) {
    const who = [row.first_name, row.last_name].filter(Boolean).join(" ");
    return who ? `${who} · ${row.email}` : row.email;
  }
  if (typeof row.slug === "string" && row.slug) return row.slug;
  if (typeof row.key === "string" && row.key) return row.key;
  return String(row.id).slice(0, 8);
}

const lookupCache = new Map<string, Row[]>();
async function loadLookup(endpoint: string): Promise<Row[]> {
  const cached = lookupCache.get(endpoint);
  if (cached) return cached;
  const rows = await listLookup<Row>(endpoint);
  lookupCache.set(endpoint, rows);
  return rows;
}

/** Season-crop options labelled "Season · Crop" instead of bare UUIDs. */
async function loadSeasonCropOptions(): Promise<{ value: string; label: string }[]> {
  const [scs, seasons, crops] = await Promise.all([
    loadLookup("/staff/season-crops/"),
    loadLookup("/staff/seasons/"),
    loadLookup("/staff/crops/"),
  ]);
  const seasonName = new Map(seasons.map((s) => [String(s.id), String(s.name ?? s.id)]));
  const cropName = new Map(crops.map((c) => [String(c.id), String(c.name ?? c.id)]));
  return scs.map((r) => ({
    value: String(r.id),
    label: `${seasonName.get(String(r.season)) ?? String(r.season)} · ${cropName.get(String(r.crop)) ?? String(r.crop)}`,
  }));
}

export function LookupSelect({ field, value, onChange }: { field: FormField; value: string; onChange: (v: string) => void }) {
  const [options, setOptions] = useState<{ value: string; label: string }[]>([]);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (field.lookup?.endpoint === "/staff/season-crops/") {
          const opts = await loadSeasonCropOptions();
          if (!cancelled) setOptions(opts);
        } else if (field.lookup) {
          const rows = await loadLookup(field.lookup.endpoint);
          if (!cancelled) setOptions(rows.map((r) => ({ value: String(r.id), label: field.lookup?.label?.(r) ?? lookupLabel(r) })));
        }
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();
    return () => { cancelled = true; };
  }, [field.lookup]);
  if (failed) {
    return <input name={field.name} className={inputCls} placeholder="ID (lookup failed to load)" value={value} onChange={(e) => onChange(e.target.value)} required={field.required} />;
  }
  return (
    <select name={field.name} className={inputCls} value={value} onChange={(e) => onChange(e.target.value)} required={field.required}>
      <option value="">—</option>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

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
  const [regionOptions, setRegionOptions] = useState<{ value: string; label: string }[]>([]);
  const [seasonOptions, setSeasonOptions] = useState<{ value: string; label: string }[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [selected, setSelected] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionValues, setActionValues] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const res = await listResource<Row>(resource.endpoint, { page, search, status, region, season });
      setData(res);
    } catch (e) {
      setError(e instanceof ApiError ? `${e.message} (${e.code})` : "Network error — is the Django backend running?");
    } finally { setLoading(false); }
  }, [resource.endpoint, page, search, status, region, season]);

  const loadOnMount = useEffectEvent(() => {
    void load();
    void loadLookup("/staff/regions/").then((rows) =>
      setRegionOptions(rows.map((r) => ({ value: String(r.id), label: lookupLabel(r) })))).catch(() => undefined);
    void loadLookup("/staff/seasons/").then((rows) =>
      setSeasonOptions(rows.map((r) => ({ value: String(r.id), label: lookupLabel(r) })))).catch(() => undefined);
  });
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
      setFormValues({});
      await load();
    } catch (err) {
      toast.push("error", err instanceof ApiError ? `${err.message} (${err.code})` : "Create failed.");
    } finally { setBusy(false); }
  }

  async function onStatusChange(newStatus: string) {
    if (!selected) return;
    const reason = window.prompt(`Move this record to “${newStatus.replace(/_/g, " ")}”? Add a reason for the audit trail (optional):`, "");
    if (reason === null) return; // cancelled
    setBusy(true);
    try {
      const updated = await transitionResource<Row>(resource.endpoint, String(selected.id), newStatus, reason);
      setSelected(updated);
      toast.push("success", `Status changed to ${newStatus.replace(/_/g, " ")}.`);
      await load();
    } catch (err) {
      if (err instanceof ApiError && err.code === "maker_checker") {
        toast.push("error", `Maker-checker: ${err.message}`);
      } else {
        toast.push("error", err instanceof ApiError ? `${err.message} (${err.code})` : "Status change failed.");
      }
    } finally { setBusy(false); }
  }

  async function runDetailAction(action: DetailAction) {
    if (!selected) return;
    if (action.confirm && !window.confirm(action.confirm)) return;
    const body: Record<string, unknown> = { ...(action.body ?? {}) };
    for (const f of action.prompt ?? []) {
      const v = actionValues[`${action.label}:${f.name}`];
      if (v === undefined || v === "") {
        if (f.required) { toast.push("error", `${f.label} is required.`); return; }
        continue;
      }
      body[f.name] = f.type === "number" ? Number(v) : v;
    }
    setBusy(true);
    try {
      const updated = await postAction<Row>(action.path(selected), body);
      if (updated && typeof updated === "object" && "status" in updated) setSelected(updated as Row);
      toast.push("success", action.success ?? "Done.");
      setActionValues({});
      await load();
    } catch (err) {
      if (err instanceof ApiError && err.code === "maker_checker") {
        toast.push("error", `Maker-checker: ${err.message}`);
      } else {
        toast.push("error", err instanceof ApiError ? `${err.message} (${err.code})` : "Action failed.");
      }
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

  function renderFieldInput(f: FormField, value: string, onChange: (v: string) => void, idPrefix: string) {
    const id = `${idPrefix}-${f.name}`;
    if (f.type === "select") {
      return (
        <select id={id} name={f.name} required={f.required} className={inputCls} value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">—</option>
          {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      );
    }
    if (f.type === "lookup") {
      return <LookupSelect field={f} value={value} onChange={onChange} />;
    }
    if (f.type === "textarea") {
      return <textarea id={id} name={f.name} required={f.required} className={inputCls} rows={2} value={value} onChange={(e) => onChange(e.target.value)} />;
    }
    return <input id={id} name={f.name} type={f.type} required={f.required} className={inputCls} value={value} onChange={(e) => onChange(e.target.value)} />;
  }

  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const setFormValue = (name: string, v: string) => setFormValues((s) => ({ ...s, [name]: v }));
  /** "Current user" lookup fields preselect the signed-in staff user. */
  const formValue = (f: FormField) => {
    if (formValues[f.name] !== undefined) return formValues[f.name];
    if (f.type === "lookup" && f.defaultCurrentUser) {
      const me = getCurrentUserId();
      return me == null ? "" : String(me);
    }
    return "";
  };

  return (
    <div>
      <PageHeader
        title={resource.title}
        subtitle={resource.subtitle}
        actions={<>
          {extraActions}
          {!resource.readOnly && resource.createFields.length > 0 && (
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
                {renderFieldInput(f, formValue(f), (v) => setFormValue(f.name, v), "new")}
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
        <select aria-label="Filter by region" value={region} onChange={(e) => { setRegion(e.target.value); setPage(1); }} className={`${inputCls} max-w-[200px]`}>
          <option value="">All regions</option>
          {regionOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <select aria-label="Filter by season" value={season} onChange={(e) => { setSeason(e.target.value); setPage(1); }} className={`${inputCls} max-w-[200px]`}>
          <option value="">All seasons</option>
          {seasonOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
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
                <tr>{resource.columns.map((c) => <th key={c.key} className="px-4 py-3 font-medium">{c.label}</th>)}{!resource.hideStatusColumn && <th className="px-4 py-3 font-medium">Status</th>}</tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <tr key={String(row.id)} onClick={() => setSelected(row)} className="cursor-pointer border-t border-slate-100 hover:bg-sky-50">
                    {resource.columns.map((c) => (
                      <td key={c.key} className="px-4 py-3 text-slate-700">{cellValue(row, c.key, c.money)}</td>
                    ))}
                    {!resource.hideStatusColumn && <td className="px-4 py-3"><StatusBadge value={row.status} /></td>}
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
          {resource.statusOptions && !resource.readOnly && (
            <div className="mt-4">
              <label className={labelCls} htmlFor="detail-status">Change status (guarded transition)</label>
              <select id="detail-status" className={inputCls} value={String(selected.status ?? "")} disabled={busy}
                onChange={(e) => { if (e.target.value) void onStatusChange(e.target.value); }}>
                <option value="">— keep —</option>
                {resource.statusOptions.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
              </select>
              <p className="mt-1 text-xs text-slate-500">Uses POST …/transition/ with a reason for the audit trail. An illegal move returns 409; maker-checker is enforced server-side (403).</p>
            </div>
          )}
          {(resource.detailActions ?? []).filter((a) => !a.showWhen || a.showWhen(selected)).map((a) => (
            <div key={a.label} className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
              {(a.prompt ?? []).map((f) => (
                <div key={f.name} className="mb-2">
                  <label className={labelCls} htmlFor={`act-${a.label}-${f.name}`}>{f.label}{f.required ? " *" : ""}</label>
                  {renderFieldInput(f, actionValues[`${a.label}:${f.name}`] ?? "", (v) => setActionValues((s) => ({ ...s, [`${a.label}:${f.name}`]: v })), `act-${a.label}`)}
                </div>
              ))}
              <button type="button" onClick={() => void runDetailAction(a)} disabled={busy} className={btnPrimary}>
                {a.label}
              </button>
              {a.hint && <p className="mt-1 text-xs text-slate-500">{a.hint}</p>}
            </div>
          ))}
          {!resource.readOnly && (
            <button type="button" onClick={() => void onDelete()} disabled={busy} className="mt-4 rounded-md bg-red-700 px-3 py-2 text-sm font-medium text-white hover:bg-red-800 disabled:opacity-50">
              Soft-delete
            </button>
          )}
        </div>
      )}
    </div>
  );
}
