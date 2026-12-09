"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function AuditPage() {
  return <ResourcePage resource={RESOURCES["audit-logs"]} />;
}
