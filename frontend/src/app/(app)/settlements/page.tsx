"use client";
import { useState, type FormEvent } from "react";
import ResourcePage, { LookupSelect } from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";
import { ApiError, postAction } from "../../../lib/api";
import { btnPrimary, inputCls, labelCls, useToast } from "../../../components/ui";
import type { Row } from "../../../lib/resources";

function ComputeForm() {
  const toast = useToast();
  const [lotId, setLotId] = useState("");
  const [price, setPrice] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Row | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setResult(null);
    try {
      const body: Record<string, unknown> = { lot_id: lotId };
      if (price) body.price_per_kg = Number(price);
      const s = await postAction<Row>("/staff/settlements/compute/", body);
      setResult(s);
      toast.push("success", `Settlement ${String(s.code ?? "")} computed — net payable shown below.`);
    } catch (err) {
      toast.push("error", err instanceof ApiError ? `${err.message} (${err.code})` : "Compute failed.");
    } finally { setBusy(false); }
  }

  return (
    <form onSubmit={onSubmit} className="mb-5 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-800">Compute a settlement</h2>
      <p className="mt-1 text-xs text-slate-500">
        POST /staff/settlements/compute/ — splits a harvest lot by the configured rules (price per kg and
        deductions resolve from config when left blank; the resolved rules are snapshotted onto the settlement).
        A computed settlement still needs a second person to approve it.
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <div>
          <label className={labelCls} htmlFor="compute-lot">Harvest lot *</label>
          <LookupSelect field={{ name: "lot_id", label: "Harvest lot", type: "lookup", lookup: { endpoint: "/staff/harvest-lots/" }, required: true }} value={lotId} onChange={setLotId} />
        </div>
        <div>
          <label className={labelCls} htmlFor="compute-price">Price per kg (KES) — blank = config</label>
          <input id="compute-price" className={inputCls} type="number" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} />
        </div>
        <div className="flex items-end">
          <button type="submit" disabled={busy || !lotId} className={btnPrimary}>{busy ? "Computing…" : "Compute settlement"}</button>
        </div>
      </div>
      {result && (
        <p className="mt-3 text-sm text-slate-700">
          Computed <strong>{String(result.code)}</strong> — gross {String(result.gross_amount)} · deductions {String(result.total_deductions)} · net payable <strong>{String(result.net_payable)}</strong> · status {String(result.status)}. Approve it from the list below.
        </p>
      )}
    </form>
  );
}

export default function Page() {
  return (
    <div>
      <ComputeForm />
      <ResourcePage resource={RESOURCES["settlements"]} />
    </div>
  );
}
