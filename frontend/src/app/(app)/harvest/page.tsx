"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function Page() {
  return (
    <div className="space-y-10">
      <ResourcePage resource={RESOURCES["harvest-lots"]} />
      <ResourcePage resource={RESOURCES.aggregations} />
      <ResourcePage resource={RESOURCES.sales} />
    </div>
  );
}
