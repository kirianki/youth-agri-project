"use client";
import ResourcePage from "../../../../components/ResourcePage";
import { RESOURCES } from "../../../../lib/resources";

export default function Page() {
  return (
    <div>
      <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        <strong>Known gap:</strong> the API has no journal-lines endpoint, so lines cannot be added to a
        journal from this UI yet — a journal created here has no lines and cannot be posted (posting
        requires at least one line and balanced debit = credit). Post and Reverse are wired and will work
        once lines exist (e.g. created by settlement posting or added via the backend). Journals are
        append-only once posted; corrections are reversals.
      </div>
      <ResourcePage resource={RESOURCES["journals"]} />
    </div>
  );
}
