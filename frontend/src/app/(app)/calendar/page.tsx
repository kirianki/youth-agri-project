"use client";
import { useEffect, useMemo, useState } from "react";
import { ApiError, listResource } from "../../../lib/api";
import { fmtDate } from "../../../lib/format";
import type { Row } from "../../../lib/resources";
import { btnSecondary, ErrorState, PageHeader, Spinner, StatusBadge } from "../../../components/ui";

function monthStart(d: Date) { return new Date(d.getFullYear(), d.getMonth(), 1); }

export default function CalendarPage() {
  const [cursor, setCursor] = useState(() => monthStart(new Date()));
  const [events, setEvents] = useState<Row[]>([]);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const res = await listResource<Row>("/staff/calendar-events/", { page_size: 200 });
        if (!cancelled) setEvents(res.results);
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not reach the Django API.");
      } finally { if (!cancelled) setLoading(false); }
    })();
    return () => { cancelled = true; };
  }, []);

  const days = useMemo(() => {
    const first = monthStart(cursor);
    const startPad = (first.getDay() + 6) % 7; // Monday-first
    const out: (Date | null)[] = Array.from({ length: startPad }, () => null);
    const dim = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
    for (let d = 1; d <= dim; d++) out.push(new Date(cursor.getFullYear(), cursor.getMonth(), d));
    return out;
  }, [cursor]);

  const byDay = useMemo(() => {
    const m = new Map<string, Row[]>();
    for (const ev of events) {
      const key = String(ev.starts_at ?? "").slice(0, 10);
      if (!key) continue;
      m.set(key, [...(m.get(key) ?? []), ev]);
    }
    return m;
  }, [events]);

  const dayEvents = selectedDay ? byDay.get(selectedDay) ?? [] : [];

  return (
    <div>
      <PageHeader title="Project calendar" subtitle="One calendar: training, planting, distribution, harvest, payments and report deadlines. Source: GET /api/v1/staff/calendar-events/."
        actions={<a href="/api/v1/staff/calendar/export.ics" className={btnSecondary} download>Download .ics</a>} />
      <div className="mb-4 flex items-center gap-2">
        <button type="button" className={btnSecondary} onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))}>← Previous</button>
        <span className="min-w-40 text-center text-sm font-semibold text-slate-800">{cursor.toLocaleDateString("en-KE", { month: "long", year: "numeric" })}</span>
        <button type="button" className={btnSecondary} onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))}>Next →</button>
        <button type="button" className={btnSecondary} onClick={() => setCursor(monthStart(new Date()))}>Today</button>
      </div>
      {loading ? <Spinner /> : error ? <ErrorState message={error} /> : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-2">
            <div className="grid grid-cols-7 gap-1 text-center text-xs font-medium text-slate-500">
              {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="py-1">{d}</div>)}
              {days.map((d, i) => {
                if (!d) return <div key={`pad-${i}`} />;
                const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
                const evs = byDay.get(key) ?? [];
                const isToday = key === new Date().toISOString().slice(0, 10);
                return (
                  <button key={key} type="button" onClick={() => setSelectedDay(key)}
                    className={`min-h-16 rounded-md border p-1 text-left text-xs ${selectedDay === key ? "border-sky-600 bg-sky-50" : "border-slate-100 hover:bg-slate-50"} ${isToday ? "ring-1 ring-sky-600" : ""}`}>
                    <span className="font-semibold text-slate-700">{d.getDate()}</span>
                    {evs.slice(0, 2).map((ev) => <span key={String(ev.id)} className="mt-0.5 block truncate rounded bg-sky-100 px-1 text-[10px] text-sky-800">{String(ev.title)}</span>)}
                    {evs.length > 2 && <span className="text-[10px] text-slate-500">+{evs.length - 2} more</span>}
                  </button>
                );
              })}
            </div>
          </div>
          <aside className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-800">{selectedDay ? fmtDate(selectedDay) : "Select a day"}</h2>
            {selectedDay && dayEvents.length === 0 && <p className="mt-2 text-sm text-slate-500">No events on this day.</p>}
            <ul className="mt-3 space-y-3">
              {dayEvents.map((ev) => (
                <li key={String(ev.id)} className="border-b border-slate-100 pb-2 text-sm">
                  <p className="font-medium text-slate-800">{String(ev.title)}</p>
                  <p className="mt-0.5 text-xs text-slate-500">{fmtDate(String(ev.starts_at))} · <StatusBadge value={ev.event_type} /></p>
                </li>
              ))}
            </ul>
          </aside>
        </div>
      )}
    </div>
  );
}
