'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  API_PREFIX,
  apiFetch,
  clearStoredToken,
  getStoredToken,
  SESSION_EXPIRED_EVENT,
  setStoredToken,
  type AuthResponse,
  type AuthUser,
  type IndependentRegistrationPayload,
  type PlantelInfo,
  type SchoolRegistrationPayload,
  type SchoolRegistrationResponse,
  type TokenResponse,
  type UserRegistrationPayload,
} from '@/lib/api';

type AuthContextValue = {
  user: AuthUser | null;
  token: string | null;
  loading: boolean;
  login(usernameOrEmail: string, password: string): Promise<AuthUser>;
  registerUser(payload: UserRegistrationPayload): Promise<AuthUser>;
  registerIndependent(payload: IndependentRegistrationPayload): Promise<AuthUser>;
  registerSchool(payload: SchoolRegistrationPayload): Promise<{ user: AuthUser; school: PlantelInfo }>;
  changePassword(currentPassword: string, newPassword: string): Promise<void>;
  logout(): void;
  refreshUser(): Promise<AuthUser | null>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    clearStoredToken();
    setToken(null);
    setUser(null);
  }, []);

  const startSession = useCallback((accessToken: string, sessionUser: AuthUser) => {
    setStoredToken(accessToken);
    setToken(accessToken);
    setUser(sessionUser);
    return sessionUser;
  }, []);

  const refreshUser = useCallback(async () => {
    if (!getStoredToken()) {
      logout();
      return null;
    }
    try {
      const me = await apiFetch<AuthUser>(`${API_PREFIX}/auth/me`);
      setUser(me);
      return me;
    } catch {
      logout();
      return null;
    }
  }, [logout]);

  useEffect(() => {
    const stored = getStoredToken();
    setToken(stored);
    if (stored) void refreshUser().finally(() => setLoading(false));
    else setLoading(false);

    window.addEventListener(SESSION_EXPIRED_EVENT, logout);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, logout);
  }, [logout, refreshUser]);

  const login = useCallback(async (usernameOrEmail: string, password: string) => {
    const { access_token } = await apiFetch<TokenResponse>(`${API_PREFIX}/auth/login`, {
      method: 'POST',
      auth: false,
      body: new URLSearchParams({ username: usernameOrEmail.trim(), password }),
    });
    setStoredToken(access_token);
    try {
      const me = await apiFetch<AuthUser>(`${API_PREFIX}/auth/me`);
      return startSession(access_token, me);
    } catch (error) {
      logout();
      throw error;
    }
  }, [logout, startSession]);

  const registerUser = useCallback(async (payload: UserRegistrationPayload) => {
    const res = await apiFetch<AuthResponse>(`${API_PREFIX}/auth/register`, {
      method: 'POST',
      auth: false,
      body: JSON.stringify(payload),
    });
    return startSession(res.access_token, res.user);
  }, [startSession]);

  const registerIndependent = useCallback(async (payload: IndependentRegistrationPayload) => {
    const res = await apiFetch<AuthResponse>(`${API_PREFIX}/auth/register-independent`, {
      method: 'POST',
      auth: false,
      body: JSON.stringify(payload),
    });
    return startSession(res.access_token, res.user);
  }, [startSession]);

  const registerSchool = useCallback(async (payload: SchoolRegistrationPayload) => {
    const res = await apiFetch<SchoolRegistrationResponse>(`${API_PREFIX}/auth/register-school`, {
      method: 'POST',
      auth: false,
      body: JSON.stringify(payload),
    });
    return { user: startSession(res.access_token, res.user), school: res.plantel };
  }, [startSession]);

  const changePassword = useCallback(async (currentPassword: string, newPassword: string) => {
    await apiFetch(`${API_PREFIX}/auth/change-password`, {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
    await refreshUser();
  }, [refreshUser]);

  const value = useMemo<AuthContextValue>(() => ({
    user, token, loading, login, registerUser, registerIndependent, registerSchool, changePassword, logout, refreshUser,
  }), [user, token, loading, login, registerUser, registerIndependent, registerSchool, changePassword, logout, refreshUser]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>.');
  return context;
}
