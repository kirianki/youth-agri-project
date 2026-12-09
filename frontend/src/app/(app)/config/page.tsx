"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function ConfigPage() {
  return (
    <div className="space-y-10">
      <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
        Policy is configuration, not code. Settings are versioned and effective-dated; every material transaction stores a rule snapshot, so a later change never rewrites history or a settled payment.
      </div>
      <ResourcePage resource={RESOURCES["config-settings"]} />
      <ResourcePage resource={RESOURCES["config-versions"]} />
    </div>
  );
}
