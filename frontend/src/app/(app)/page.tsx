"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { ApiError, getPmDashboard, listResource, type PmDashboard } from "../../lib/api";
import { fmtDate, fmtDateTime } from "../../lib/format";
import type { Row } from "../../lib/resources";
import { ErrorState, PageHeader, Spinner, StatCard, StatusBadge } from "../../components/ui";

export default function DashboardPage() {
  const [pm, setPm] = useState<PmDashboard | null>(null);
  const [obligations, setObligations] = useState<Row[]>([]);
  const [tasks, setTasks] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [dash, obs, tks] = await Promise.all([
          getPmDashboard(),
          listResource<Row>("/staff/obligations/", { status: "due", page_size: 10 }),
          listResource<Row>("/staff/tasks/", { status: "todo", page_size: 10 }),
        ]);
        if (cancelled) return;
        setPm(dash); setObligations(obs.results); setTasks(tks.results);
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? `${e.message} (${e.code})` : "Could not reach the Django API — is it running at NEXT_PUBLIC_API_URL?");
      } finally { if (!cancelled) setLoading(false); }
    })();
    return () => { cancelled = true; };
  }, []);

  if (loading) return <Spinner />;
  if (error || !pm) return <ErrorState message={error ?? "Dashboard unavailable."} onRetry={() => window.location.reload()} />;

  return (
    <div>
      <PageHeader title="PM cockpit" subtitle="What is due next, what is late, and what is blocking the next gate. Data is live from GET /api/v1/staff/dashboard/pm/." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Overdue reports" value={pm.overdue_obligations} hint="Reporting obligations past their due date" />
        <StatCard label="Tasks due this week" value={pm.tasks_due_this_week} hint="Todo / in-progress tasks due" />
        <StatCard label="Blocked tasks" value={pm.blocked_tasks} hint="Tasks waiting on something else" />
        <StatCard label="Open risks" value={pm.open_risks} hint="Risks open or occurred" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Next report due</h2>
            <Link href="/obligations" className="text-sm font-medium text-sky-700 hover:underline">All obligations →</Link>
          </div>
          {pm.next_report_due.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">Nothing due. Reporting frequency is a project setting, not fixed weekly.</p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100">
              {pm.next_report_due.map((o) => (
                <li key={o.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <span className="text-slate-700">Obligation {String(o.id).slice(0, 8)}…</span>
                  <span className="flex items-center gap-2"><StatusBadge value={o.status} /><span className="text-slate-500">{fmtDate(o.due_date)}</span></span>
                </li>
              ))}
            </ul>
          )}
          {obligations.length > 0 && (
            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Due now</p>
              <ul className="mt-2 space-y-1.5 text-sm text-slate-700">
                {obligations.slice(0, 5).map((o) => <li key={String(o.id)}>Due {fmtDate(String(o.due_date))} · <StatusBadge value={o.status} /></li>)}
              </ul>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Upcoming events</h2>
            <Link href="/calendar" className="text-sm font-medium text-sky-700 hover:underline">Calendar →</Link>
          </div>
          {pm.upcoming_events.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">No upcoming events.</p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100">
              {pm.upcoming_events.map((ev) => (
                <li key={ev.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <span className="text-slate-700">{ev.title}</span>
                  <span className="flex items-center gap-2"><StatusBadge value={ev.event_type} /><span className="text-slate-500">{fmtDateTime(ev.starts_at)}</span></span>
                </li>
              ))}
            </ul>
          )}
          {tasks.length > 0 && (
            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Open tasks</p>
              <ul className="mt-2 space-y-1.5 text-sm text-slate-700">
                {tasks.slice(0, 5).map((t) => <li key={String(t.id)}>{String(t.title)} · due {fmtDate(String(t.due_date))}</li>)}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
