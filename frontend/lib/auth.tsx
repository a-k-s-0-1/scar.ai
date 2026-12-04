"use client";

// The signed-in account, as one provider the console reads.
//
// The token lives in localStorage so a reload keeps the session; the account
// itself is re-read from `/api/auth/me` on load, because the token is the only
// truth and a cached account can be stale (balances change on every start).

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import {
  getMe,
  login as apiLogin,
  logout as apiLogout,
  signup as apiSignup,
} from "./api";
import { clearToken, readToken, writeToken } from "./authToken";
import type { Account, LoginRequest, SignupRequest } from "./types";

export type AuthStatus =
  | "loading"
  | "authenticated"
  | "unauthenticated"
  | "error";

export interface AuthContextValue {
  status: AuthStatus;
  account: Account | null;
  error: string | null;
  login: (body: LoginRequest) => Promise<Account>;
  signup: (body: SignupRequest) => Promise<Account>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  setAccount: (account: Account) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [account, setAccount] = useState<Account | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!readToken()) {
      setAccount(null);
      setStatus("unauthenticated");
      return;
    }
    try {
      setAccount(await getMe());
      setStatus("authenticated");
    } catch {
      // A rejected token is already cleared by the API client.
      setAccount(null);
      setStatus("unauthenticated");
    }
  }, []);

  useEffect(() => {
    // Restore the stored session after the first render: yielding first keeps
    // the update out of the effect body, so the console shows "restoring" for
    // that first paint instead of flashing signed out and back in.
    let cancelled = false;
    void (async () => {
      await Promise.resolve();
      if (!cancelled) await refresh();
    })();
    return () => {
      cancelled = true;
    };
  }, [refresh]);

  const login = useCallback(async (body: LoginRequest) => {
    setError(null);
    try {
      const session = await apiLogin(body);
      writeToken(session.token);
      setAccount(session.account);
      setStatus("authenticated");
      return session.account;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
      throw err;
    }
  }, []);

  const signup = useCallback(async (body: SignupRequest) => {
    setError(null);
    try {
      const session = await apiSignup(body);
      writeToken(session.token);
      setAccount(session.account);
      setStatus("authenticated");
      return session.account;
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create the account."
      );
      throw err;
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiLogout();
    } catch {
      // Revoking is best effort: the local token must be dropped regardless,
      // otherwise a failed request leaves the browser signed in.
    }
    clearToken();
    setAccount(null);
    setStatus("unauthenticated");
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      account,
      error,
      login,
      signup,
      logout,
      refresh,
      setAccount,
    }),
    [status, account, error, login, signup, logout, refresh]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return value;
}
