"use client";
import { useState, type FormEvent } from "react";
import ResourcePage, { LookupSelect } from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";
import { ApiError, postAction } from "../../../lib/api";
import { btnPrimary, inputCls, labelCls, useToast } from "../../../components/ui";

function GenerateForm() {
  const toast = useToast();
  const [reportType, setReportType] = useState("management");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [region, setRegion] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const body: Record<string, unknown> = { report_type: reportType, period_start: periodStart, period_end: periodEnd };
      if (region) body.region = region;
      await postAction("/staff/report-drafts/generate/", body);
      toast.push("success", "Report draft generated — figures computed and locked; review it below, then sign off.");
    } catch (err) {
      toast.push("error", err instanceof ApiError ? `${err.message} (${err.code})` : "Generate failed.");
    } finally { setBusy(false); }
  }

  return (
    <form onSubmit={onSubmit} className="mb-5 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-800">Generate a report draft</h2>
      <p className="mt-1 text-xs text-slate-500">
        POST /staff/report-drafts/generate/ — figures are computed and locked from system data, then the
        narrative is drafted (AI, narrative-only). A named human must sign off before anything is sent.
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-4">
        <div>
          <label className={labelCls} htmlFor="gen-type">Report type *</label>
          <select id="gen-type" className={inputCls} value={reportType} onChange={(e) => setReportType(e.target.value)}>
            {["donor", "management", "region", "season", "financial"].map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}
          </select>
        </div>
        <div>
          <label className={labelCls} htmlFor="gen-from">Period from *</label>
          <input id="gen-from" type="date" className={inputCls} value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} required />
        </div>
        <div>
          <label className={labelCls} htmlFor="gen-to">Period to *</label>
          <input id="gen-to" type="date" className={inputCls} value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} required />
        </div>
        <div>
          <label className={labelCls} htmlFor="gen-region">Region (optional)</label>
          <LookupSelect field={{ name: "region", label: "Region", type: "lookup", lookup: { endpoint: "/staff/regions/" } }} value={region} onChange={setRegion} />
        </div>
      </div>
      <button type="submit" disabled={busy} className={`${btnPrimary} mt-3`}>{busy ? "Generating…" : "Generate draft"}</button>
    </form>
  );
}

export default function ReportsPage() {
  return (
    <div>
      <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        <strong>AI drafts, humans decide.</strong> Drafts are generated from locked system figures with an
        AI-written narrative; a named person signs off, and only then can a report be sent. Nothing goes to
        a donor without that sign-off.
      </div>
      <GenerateForm />
      <ResourcePage resource={RESOURCES["report-drafts"]} />
    </div>
  );
}
