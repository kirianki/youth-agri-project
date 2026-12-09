"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ApiError, listResource } from "../../../lib/api";
import { fmtDate } from "../../../lib/format";
import type { Row } from "../../../lib/resources";
import { btnSecondary, ErrorState, PageHeader, Spinner, StatusBadge } from "../../../components/ui";

export default function WorkplanPage() {
  const [tasks, setTasks] = useState<Row[]>([]);
  const [milestones, setMilestones] = useState<Row[]>([]);
  const [workplan, setWorkplan] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [t, m, w] = await Promise.all([
          listResource<Row>("/staff/tasks/", { page_size: 100 }),
          listResource<Row>("/staff/milestones/", { page_size: 100 }),
          listResource<Row>("/staff/workplan-items/", { page_size: 100 }),
        ]);
        if (!cancelled) { setTasks(t.results); setMilestones(m.results); setWorkplan(w.results); }
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not reach the Django API.");
      } finally { if (!cancelled) setLoading(false); }
    })();
    return () => { cancelled = true; };
  }, []);

  const { min, span } = useMemo(() => {
    const dates = [...tasks, ...milestones].map((r) => String(r.due_date ?? "")).filter(Boolean).sort();
    const first = dates[0] ? Date.parse(dates[0]) : 0;
    const last = dates[dates.length - 1] ? Date.parse(dates[dates.length - 1]) : 0;
    const lo = first || 0;
    return { min: lo, span: Math.max(last - lo, 86400000) };
  }, [tasks, milestones]);
  const pct = (d: string) => Math.max(0, Math.min(100, ((Date.parse(d) - min) / span) * 100));

  return (
    <div>
      <PageHeader
        title="Workplan & Gantt"
        subtitle="Workplan items, tasks and milestones on one timeline (GET /staff/workplan-items/, /staff/tasks/, /staff/milestones/)."
        actions={<>
          <Link href="/projects/workplan" className={btnSecondary}>Workplan items</Link>
          <Link href="/projects/tasks" className={btnSecondary}>Tasks</Link>
          <Link href="/projects/milestones" className={btnSecondary}>Milestones</Link>
          <Link href="/projects/risks" className={btnSecondary}>Risks</Link>
        </>}
      />
      {loading ? <Spinner /> : error ? <ErrorState message={error} /> : (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          {tasks.length === 0 && milestones.length === 0 && workplan.length === 0 ? (
            <p className="text-sm text-slate-500">No tasks, milestones or workplan items yet — create them from the Tasks, Milestones and Workplan items pages.</p>
          ) : (
            <div className="space-y-3">
              {workplan.map((w) => (
                <div key={String(w.id)} className="flex items-center gap-3 text-sm">
                  <span className="w-56 shrink-0 truncate font-medium text-slate-800">▣ {String(w.title)}</span>
                  <div className="relative h-3 flex-1 rounded bg-slate-100">
                    <span className="absolute top-0 h-3 rounded bg-emerald-600" style={{ left: `${pct(String(w.planned_start ?? ""))}%`, width: `${Math.max(2, pct(String(w.planned_end ?? "")) - pct(String(w.planned_start ?? "")))}%` }} />
                  </div>
                  <span className="w-28 shrink-0 text-right text-xs text-slate-500">{fmtDate(String(w.planned_end))} · {String(w.percent_complete ?? 0)}%</span>
                  <StatusBadge value={w.status} />
                </div>
              ))}
              {milestones.map((m) => (
                <div key={String(m.id)} className="flex items-center gap-3 text-sm">
                  <span className="w-56 shrink-0 truncate font-medium text-slate-800">◆ {String(m.title)}</span>
                  <div className="relative h-3 flex-1 rounded bg-slate-100">
                    <span className="absolute top-0 h-3 w-1.5 -translate-x-1/2 rounded bg-amber-500" style={{ left: `${pct(String(m.due_date ?? ""))}%` }} />
                  </div>
                  <span className="w-28 shrink-0 text-right text-xs text-slate-500">{fmtDate(String(m.due_date))}</span>
                  <StatusBadge value={m.status} />
                </div>
              ))}
              {tasks.map((t) => (
                <div key={String(t.id)} className="flex items-center gap-3 text-sm">
                  <span className="w-56 shrink-0 truncate text-slate-700">{String(t.title)}</span>
                  <div className="relative h-3 flex-1 rounded bg-slate-100">
                    <span className="absolute top-0 h-3 rounded bg-sky-600" style={{ left: "0%", width: `${Math.max(4, pct(String(t.due_date ?? "")))}%` }} />
                  </div>
                  <span className="w-28 shrink-0 text-right text-xs text-slate-500">{fmtDate(String(t.due_date))}</span>
                  <StatusBadge value={t.status} />
                </div>
              ))}
            </div>
          )}
          <p className="mt-4 text-xs text-slate-500">Workplan bars run from planned start to planned end. Task bars run from the earliest due date in view to the task due date. Baselines, dependencies and critical path are design §14 items for a later iteration.</p>
        </div>
      )}
    </div>
  );
}
