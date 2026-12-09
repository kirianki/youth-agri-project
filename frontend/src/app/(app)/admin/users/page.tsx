"use client";
import { EmptyState, PageHeader } from "../../../../components/ui";

export default function AdminUsersPage() {
  return (
    <div>
      <PageHeader title="Staff & access" subtitle="Staff accounts, roles and region scopes." />
      <EmptyState title="No staff-user list endpoint in the Django API yet" />
      <div className="mt-4 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-700 shadow-sm">
        <p>The backend exposes staff users only via <code className="rounded bg-slate-100 px-1">GET /api/v1/auth/me/</code> (the signed-in user) and the Django admin. There is no <code className="rounded bg-slate-100 px-1">/staff/users/</code> list endpoint in the router, and <code className="rounded bg-slate-100 px-1">/staff/accounts/</code> is the chart of accounts, not people.</p>
        <p className="mt-2">Until the backend adds a staff-user viewset, manage staff accounts in the Django admin (<code className="rounded bg-slate-100 px-1">/admin/</code>). Access there never bypasses approvals, maker-checker, audit or scope checks. Youth credentials are managed per the technical design §7 — youths have no web login.</p>
      </div>
    </div>
  );
}
