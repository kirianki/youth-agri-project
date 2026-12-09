"use client";
import ResourcePage from "../../../../components/ResourcePage";
import { RESOURCES } from "../../../../lib/resources";

export default function WorkplanItemsPage() {
  return <ResourcePage resource={RESOURCES["workplan-items"]} />;
}
