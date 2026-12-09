"use client";
import ResourcePage from "../../../../components/ResourcePage";
import { RESOURCES } from "../../../../lib/resources";

export default function StoresPage() {
  return (
    <div className="space-y-10">
      <ResourcePage resource={RESOURCES.stores} />
      <ResourcePage resource={RESOURCES["goods-receipts"]} />
    </div>
  );
}
