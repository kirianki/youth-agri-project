"use client";
import ResourcePage from "../../../../components/ResourcePage";
import { RESOURCES } from "../../../../lib/resources";

export default function AdminUsersPage() {
  return (
    <div>
      <div className="mb-4 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
        Staff accounts, roles and region scopes — GET /api/v1/staff/staff-users/ (superuser / manage-users
        permission only). Accounts created here have no password set: set one in the Django admin
        (<code className="rounded bg-sky-100 px-1">/admin/</code>) before the person signs in. Youths have
        no web login — their credentials are managed per the technical design §7.
      </div>
      <ResourcePage resource={RESOURCES["staff-users"]} />
    </div>
  );
}
