"use client";
import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../../lib/auth";
import { DEMO_MODE } from "../../lib/api";
import { btnPrimary, inputCls, labelCls } from "../../components/ui";

export default function LoginPage() {
  const { login, demo } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null); setBusy(true);
    try {
      await login(username, password);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally { setBusy(false); }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#020B1E] px-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl">
        <p className="text-xs font-semibold uppercase tracking-wider text-sky-700">Three Twelve Technologies</p>
        <h1 className="mt-2 text-2xl font-semibold text-slate-900">Youth Agriculture</h1>
        <p className="mt-1 text-sm text-slate-500">Staff back office — project staff only. Youths sign in on the offline reporting app; donors, landowners and suppliers have no login.</p>
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div>
            <label className={labelCls} htmlFor="username">Username or email</label>
            <input id="username" className={inputCls} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
          </div>
          <div>
            <label className={labelCls} htmlFor="password">Password</label>
            <input id="password" type="password" className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          </div>
          {error && <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">{error}</p>}
          <button type="submit" disabled={busy} className={`${btnPrimary} w-full py-2.5`}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
        {demo && <p className="mt-4 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">Demo mode is on (NEXT_PUBLIC_DEMO_MODE=true): any username/password signs in with demo data. Turn it off for live use.</p>}
        {!DEMO_MODE && <p className="mt-4 text-xs text-slate-500">Backend gap: POST /api/v1/auth/login/ is specified in the design (§34.2) but not yet implemented in Django — only GET /api/v1/auth/me/ exists. Until it lands, sign in via a Django admin session, or enable demo mode.</p>}
      </div>
    </main>
  );
}
