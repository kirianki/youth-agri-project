"use client";
import { useState, type FormEvent } from "react";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";
import { ApiError, postAction } from "../../../lib/api";
import { btnPrimary, inputCls, labelCls, useToast } from "../../../components/ui";
import type { Row } from "../../../lib/resources";

function BatchForm() {
  const toast = useToast();
  const [ids, setIds] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Row | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const instruction_ids = ids.split(/[,\s]+/).map((s) => s.trim()).filter(Boolean);
    if (instruction_ids.length === 0) { toast.push("error", "Enter at least one payment instruction ID."); return; }
    setBusy(true); setResult(null);
    try {
      const b = await postAction<Row>("/staff/payments/batch/", { instruction_ids });
      setResult(b);
      toast.push("success", `Payment batch ${String(b.code ?? "")} created.`);
    } catch (err) {
      toast.push("error", err instanceof ApiError ? `${err.message} (${err.code})` : "Batch failed.");
    } finally { setBusy(false); }
  }

  return (
    <form onSubmit={onSubmit} className="mb-5 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-800">Create a payment batch</h2>
      <p className="mt-1 text-xs text-slate-500">
        POST /staff/payments/batch/ — groups approved instructions from one region into a batch for sending.
        Paste instruction IDs (comma- or space-separated); all must share a region. M-Pesa runs in mock mode
        until live Daraja credentials are configured.
      </p>
      <div className="mt-3">
        <label className={labelCls} htmlFor="batch-ids">Payment instruction IDs</label>
        <textarea id="batch-ids" className={inputCls} rows={2} value={ids} onChange={(e) => setIds(e.target.value)} placeholder="e.g. 4d4b19e4-… , 9f2c… " />
      </div>
      <button type="submit" disabled={busy} className={`${btnPrimary} mt-3`}>{busy ? "Creating…" : "Create batch"}</button>
      {result && <p className="mt-3 text-sm text-slate-700">Batch <strong>{String(result.code)}</strong> — total {String(result.total_amount)} · status {String(result.status)}. See Payment batches.</p>}
    </form>
  );
}

export default function Page() {
  return (
    <div>
      <BatchForm />
      <ResourcePage resource={RESOURCES["payments"]} />
    </div>
  );
}
