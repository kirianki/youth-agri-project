"use client";
import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../../lib/auth";
import { ApiError, DEMO_MODE } from "../../lib/api";
import { btnPrimary, inputCls, labelCls } from "../../components/ui";

function loginErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "account_locked") return `${err.message} Five failed attempts lock the account for 15 minutes.`;
    if (err.code === "invalid_credentials") return "Wrong email or password. Check both and try again.";
    if (err.code === "throttled" || err.status === 429) return "Too many sign-in attempts — wait a minute and try again.";
    if (err.code === "account_inactive") return "This staff account is inactive. Ask the project manager to reactivate it.";
    return err.message;
  }
  return err instanceof Error ? err.message : "Sign-in failed.";
}

export default function LoginPage() {
  const { login, verifyMfaCode, mfaPending, demo } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null); setBusy(true);
    try {
      if (mfaPending) {
        await verifyMfaCode(code.trim());
        router.push("/");
      } else {
        const needsMfa = await login(email.trim(), password);
        if (!needsMfa) router.push("/");
      }
    } catch (err) {
      setError(loginErrorMessage(err));
    } finally { setBusy(false); }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#020B1E] px-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl">
        <p className="text-xs font-semibold uppercase tracking-wider text-sky-700">Three Twelve Technologies</p>
        <h1 className="mt-2 text-2xl font-semibold text-slate-900">Youth Agriculture</h1>
        <p className="mt-1 text-sm text-slate-500">Staff back office — project staff only. Youths sign in on the offline reporting app; donors, landowners and suppliers have no login.</p>
        {mfaPending ? (
          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            <p className="rounded-md bg-sky-50 px-3 py-2 text-sm text-sky-800">Two-factor authentication is on for this account. Enter the 6-digit code from your authenticator app.</p>
            <div>
              <label className={labelCls} htmlFor="code">Authenticator code</label>
              <input id="code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} className={inputCls} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required />
            </div>
            {error && <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">{error}</p>}
            <button type="submit" disabled={busy} className={`${btnPrimary} w-full py-2.5`}>{busy ? "Verifying…" : "Verify and sign in"}</button>
          </form>
        ) : (
          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            <div>
              <label className={labelCls} htmlFor="email">Email</label>
              <input id="email" type="email" className={inputCls} value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
            </div>
            <div>
              <label className={labelCls} htmlFor="password">Password</label>
              <input id="password" type="password" className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
            </div>
            {error && <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">{error}</p>}
            <button type="submit" disabled={busy} className={`${btnPrimary} w-full py-2.5`}>{busy ? "Signing in…" : "Sign in"}</button>
          </form>
        )}
        {demo && <p className="mt-4 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">Demo mode is on (NEXT_PUBLIC_DEMO_MODE=true): any email/password signs in with demo data. Turn it off for live use.</p>}
        {!DEMO_MODE && <p className="mt-4 text-xs text-slate-500">Sign-in is POST /api/v1/auth/login/ (session + JWT). Five failed attempts lock the account for 15 minutes; accounts with 2FA are asked for an authenticator code.</p>}
      </div>
    </main>
  );
}
