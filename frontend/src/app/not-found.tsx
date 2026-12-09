import Link from "next/link";
export default function NotFound() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-3 bg-slate-100 px-4 text-center">
      <h1 className="text-2xl font-semibold text-slate-900">Page not found</h1>
      <p className="text-sm text-slate-500">That route does not exist in the staff back office.</p>
      <Link href="/" className="rounded-md bg-[#020B1E] px-4 py-2 text-sm font-medium text-white">Back to the PM cockpit</Link>
    </main>
  );
}
