"use client";
/**
 * Auth: Django session auth (staff only). The browser holds a Django
 * session cookie; /api/v1/auth/me/ proves it. Youths, donors, landowners
 * and suppliers have NO web login — see technical design §2.
 *
 * Sign-in is POST /api/v1/auth/login/ (email + password, session + JWT
 * pair). Five failed attempts lock the account for 15 minutes
 * (403 account_locked); accounts with TOTP 2FA get an MFA challenge
 * (mfa_token) to exchange at POST /auth/mfa/verify/ with a 6-digit code.
 * Sign-out is POST /api/v1/auth/logout/ (session logout + refresh
 * blacklist); POST /auth/refresh/ rotates the JWT pair.
 */
import { createContext, useCallback, useContext, useEffect, useEffectEvent, useMemo, useState, type ReactNode } from "react";
import { ApiError, DEMO_MODE, getMe, loginStaff, logoutStaff, refreshStaffJwt, setCurrentUserId, verifyMfa, type StaffUser } from "./api";
import { DEMO_USER } from "./mock";

interface AuthState {
  user: StaffUser | null;
  loading: boolean;
  demo: boolean;
  /** Signed MFA challenge token awaiting a TOTP code, or null. */
  mfaPending: string | null;
  /** True when the sign-in produced an MFA challenge (TOTP code needed). */
  login: (email: string, password: string) => Promise<boolean>;
  verifyMfaCode: (code: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  refreshTokens: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<StaffUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [mfaPending, setMfaPending] = useState<string | null>(null);
  const demo = DEMO_MODE;

  const refresh = useCallback(async () => {
    if (demo) { setUser(DEMO_USER); setCurrentUserId(DEMO_USER.id); setLoading(false); return; }
    try {
      const me = await getMe();
      setUser(me);
      setCurrentUserId(me.id);
    } catch {
      setUser(null);
      setCurrentUserId(null);
    } finally {
      setLoading(false);
    }
  }, [demo]);

  const loadMe = useEffectEvent(() => { void refresh(); });
  // Session check on mount is intentional (auth gate).
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { loadMe(); }, []);

  const login = useCallback(async (email: string, password: string): Promise<boolean> => {
    if (demo) {
      if (!email || !password) throw new Error("Enter any email and password for demo mode.");
      setUser(DEMO_USER);
      setCurrentUserId(DEMO_USER.id);
      return false;
    }
    const res = await loginStaff(email, password);
    if (res.mfa_required && res.mfa_token) {
      setMfaPending(res.mfa_token);
      return true;
    }
    setMfaPending(null);
    await refresh();
    return false;
  }, [demo, refresh]);

  const verifyMfaCode = useCallback(async (code: string) => {
    if (demo) { setUser(DEMO_USER); return; }
    if (!mfaPending) throw new Error("No MFA challenge is pending — sign in again.");
    await verifyMfa(mfaPending, code);
    setMfaPending(null);
    await refresh();
  }, [demo, mfaPending, refresh]);

  const logout = useCallback(() => {
    setUser(null);
    setCurrentUserId(null);
    setMfaPending(null);
    if (!demo) {
      void logoutStaff().catch(() => undefined);
    }
  }, [demo]);

  /** Rotate the JWT pair (reuse-detected server-side). Session auth is
   *  unaffected; a missing in-memory refresh token is not an error here. */
  const refreshTokens = useCallback(async () => {
    if (demo) return;
    try { await refreshStaffJwt(); } catch (err) {
      if (err instanceof ApiError && err.code === "no_refresh_token") return;
      throw err;
    }
  }, [demo]);

  const value = useMemo(() => ({ user, loading, demo, mfaPending, login, verifyMfaCode, logout, refresh, refreshTokens }),
    [user, loading, demo, mfaPending, login, verifyMfaCode, logout, refresh, refreshTokens]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** Role/scope-aware UI helper. Hiding a control is never the control —
 *  the Django API enforces roles and scopes on every request (§7, §33).
 *  This only keeps the UI tidy. */
export function can(user: StaffUser | null): boolean {
  return !!user;
}
