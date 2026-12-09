"use client";
import ResourcePage from "../../../components/ResourcePage";
import { RESOURCES } from "../../../lib/resources";

export default function ReferencePage() {
  return (
    <div className="space-y-10">
      <ResourcePage resource={RESOURCES.projects} />
      <ResourcePage resource={RESOURCES.regions} />
      <ResourcePage resource={RESOURCES.seasons} />
      <ResourcePage resource={RESOURCES.crops} />
      <ResourcePage resource={RESOURCES.sites} />
    </div>
  );
}
