"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function ApprovalsPage() {
  return (
    <div>
      <div className="mb-4 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
        Second-person approvals requested by the system. Maker-checker is enforced: you cannot decide a
        request you made yourself (403), and a request can only be decided while it is pending.
      </div>
      <ResourcePage resource={RESOURCES.approvals} />
    </div>
  );
}
