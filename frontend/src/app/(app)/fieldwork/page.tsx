"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function FieldworkPage() {
  return (
    <div className="space-y-10">
      <ResourcePage resource={RESOURCES["field-visits"]} />
      <ResourcePage resource={RESOURCES.issues} />
    </div>
  );
}
