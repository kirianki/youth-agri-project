"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function ReportsPage() {
  return (
    <div>
      <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        <strong>AI drafts, humans decide.</strong> The design specifies POST /staff/report-drafts/generate/ and a sign-off flow (§18, §34.2);
        the Django backend currently only exposes the report-drafts CRUD endpoints, so drafts are created here and moved to
        <em> signed_off</em> by changing status in the detail panel. Nothing is sent to a donor without a named sign-off.
      </div>
      <ResourcePage resource={RESOURCES["report-drafts"]} />
    </div>
  );
}
