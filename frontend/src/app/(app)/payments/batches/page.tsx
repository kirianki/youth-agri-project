"use client";
import ResourcePage from "../../../../components/ResourcePage";
import { RESOURCES } from "../../../../lib/resources";

export default function PaymentBatchesPage() {
  return <ResourcePage resource={RESOURCES["payment-batches"]} />;
}
