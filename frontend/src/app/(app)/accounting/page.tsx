"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function AccountingPage() {
  return (
    <div className="space-y-10">
      <ResourcePage resource={RESOURCES.accounts} />
      <ResourcePage resource={RESOURCES["accounting-periods"]} />
      <ResourcePage resource={RESOURCES.budgets} />
    </div>
  );
}
