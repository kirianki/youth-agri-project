"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function LandPage() {
  return (
    <div className="space-y-10">
      <ResourcePage resource={RESOURCES.parcels} />
      <ResourcePage resource={RESOURCES.leases} />
      <ResourcePage resource={RESOURCES.plots} />
      <ResourcePage resource={RESOURCES["plot-allocations"]} />
    </div>
  );
}
