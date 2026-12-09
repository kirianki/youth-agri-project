"use client";
/**
 * Auth: Django session auth (staff only). The browser holds a Django
 * session cookie; /api/v1/auth/me/ proves it. Youths, donors, landowners
 * and suppliers have NO web login — see technical design §2.
 *
 * BACKEND GAP — login endpoint: the design (§34.2) specifies
 * POST /api/v1/auth/login/, but the Django backend currently exposes
 * only GET /api/v1/auth/me/. Until the backend adds a session-login
 * endpoint, live login will fail with a clear message; use demo mode
 * (NEXT_PUBLIC_DEMO_MODE=true) to explore the UI, or sign in via the
 * Django admin session and reload.
 */
import { createContext, useCallback, useContext, useEffect, useEffectEvent, useMemo, useState, type ReactNode } from "react";
import { ApiError, DEMO_MODE, getMe, type StaffUser } from "./api";
import { DEMO_USER } from "./mock";

interface AuthState {
  user: StaffUser | null;
  loading: boolean;
  demo: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<StaffUser | null>(null);
  const [loading, setLoading] = useState(true);
  const demo = DEMO_MODE;

  const refresh = useCallback(async () => {
    if (demo) { setUser(DEMO_USER); setLoading(false); return; }
    try {
      const me = await getMe();
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [demo]);

  const loadMe = useEffectEvent(() => { void refresh(); });
  // Session check on mount is intentional (auth gate).
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { loadMe(); }, []);

  const login = useCallback(async (username: string, password: string) => {
    if (demo) {
      if (!username || !password) throw new Error("Enter any username and password for demo mode.");
      setUser(DEMO_USER);
      return;
    }
    // Design endpoint (§34.2). Not yet implemented in the Django backend:
    // a 404/405 here is a backend gap, not a wrong password.
    const res = await fetch("/api/v1/auth/login/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ username, password }),
    });
    if (res.status === 404 || res.status === 405) {
      throw new ApiError(res.status, "login_not_implemented",
        "Login endpoint POST /api/v1/auth/login/ is not implemented in the Django backend yet (only GET /api/v1/auth/me/ exists). Sign in via the Django admin session, enable demo mode, or ask the backend team to add the endpoint.");
    }
    if (!res.ok) {
      let msg = "Sign-in failed. Check your username and password.";
      try { const b = await res.json(); msg = b?.error?.message ?? msg; } catch { /* keep default */ }
      throw new ApiError(res.status, "login_failed", msg);
    }
    await refresh();
  }, [demo, refresh]);

  const logout = useCallback(() => {
    setUser(null);
    if (!demo) {
      void fetch("/api/v1/auth/logout/", { method: "POST", credentials: "include" }).catch(() => undefined);
    }
  }, [demo]);

  const value = useMemo(() => ({ user, loading, demo, login, logout, refresh }), [user, loading, demo, login, logout, refresh]);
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
