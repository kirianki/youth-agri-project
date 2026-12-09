"use client";
import { useEffect, useState } from "react";
import { ApiError, getSyncHealth, type SyncHealth } from "../../../lib/api";
import { fmtDateTime } from "../../../lib/format";
import { ErrorState, PageHeader, Spinner, StatCard } from "../../../components/ui";

export default function SyncHealthPage() {
  const [health, setHealth] = useState<SyncHealth | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const h = await getSyncHealth();
        if (!cancelled) setHealth(h);
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not reach the Django API.");
      } finally { if (!cancelled) setLoading(false); }
    })();
    return () => { cancelled = true; };
  }, []);

  if (loading) return <Spinner />;
  if (error || !health) return <ErrorState message={error ?? "Sync health unavailable."} onRetry={() => window.location.reload()} />;

  return (
    <div>
      <PageHeader title="Sync health" subtitle="Offline youth-app sync, outbox backlog and failed payments. Source: GET /api/v1/staff/sync-health/." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Unprocessed outbox events" value={health.unprocessed_outbox_events} hint="Events waiting to be relayed" />
        <StatCard label="Failed payments" value={health.failed_payments} hint="Payment instructions in failed status" />
        <StatCard label="Recent sync batches" value={health.recent_sync_batches.length} hint="Last 10 batches from youth devices" />
        <StatCard label="Last obligation sweep" value={health.last_obligation_sweep_at ? fmtDateTime(health.last_obligation_sweep_at) : "—"} hint="Most recent obligation status change" />
      </div>

      {health.failed_payment_ids.length > 0 && (
        <section className="mt-6 rounded-xl border border-red-200 bg-red-50 p-5 shadow-sm">
          <h2 className="text-base font-semibold text-red-900">Failed payments need attention</h2>
          <ul className="mt-2 space-y-1 text-sm text-red-800">
            {health.failed_payment_ids.map((id) => <li key={id}>{id}</li>)}
          </ul>
        </section>
      )}

      <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Recent sync batches</h2>
        {health.recent_sync_batches.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No sync batches yet — youth devices have not synced.</p>
        ) : (
          <table className="mt-3 w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-2">Batch</th><th className="px-4 py-2">Received</th><th className="px-4 py-2">Items</th><th className="px-4 py-2">Accepted</th><th className="px-4 py-2">Rejected</th></tr>
            </thead>
            <tbody>
              {health.recent_sync_batches.map((b) => (
                <tr key={b.id} className="border-t border-slate-100">
                  <td className="px-4 py-2 text-slate-700">{String(b.id).slice(0, 8)}…</td>
                  <td className="px-4 py-2 text-slate-700">{fmtDateTime(b.received_at)}</td>
                  <td className="px-4 py-2 text-slate-700">{b.item_count}</td>
                  <td className="px-4 py-2 text-slate-700">{b.accepted_count}</td>
                  <td className="px-4 py-2 text-slate-700">{b.rejected_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
