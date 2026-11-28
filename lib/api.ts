'use client';

import { useCallback, useEffect, useState } from 'react';

// Every piece of platform content comes from the FastAPI backend.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';
const PREFIX = '/api/v1';
const TOKEN_KEY = 'aula-retos-token';

export function readToken() {
  try { return window.localStorage.getItem(TOKEN_KEY); } catch { return null; }
}
export function storeToken(token: string | null) {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch { /* no storage: the session lasts as long as the tab */ }
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

type Options = { method?: string; json?: unknown; form?: Record<string, string> };

export async function api<T>(path: string, { method, json, form }: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = readToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  if (form) body = new URLSearchParams(form);

  let response: Response;
  try {
    response = await fetch(`${API_URL}${PREFIX}${path}`, { method: method ?? (body ? 'POST' : 'GET'), headers, body });
  } catch {
    throw new ApiError('No se pudo conectar con el servidor de Aula de Retos.', 0);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const message = typeof detail === 'string' ? detail
      : Array.isArray(detail) ? detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(' ')
      : '';
    throw new ApiError(message || 'La solicitud no se completó.', response.status);
  }
  return data as T;
}

/** Loads `path` (nothing when null) and exposes a reload. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!path) return;
    let current = true;
    api<T>(path)
      .then(data => { if (current) setState({ path, data }); })
      .catch((e: Error) => { if (current) setState({ path, error: e.message }); });
    return () => { current = false; };
  }, [path, version]);

  const reload = useCallback(() => setVersion(v => v + 1), []);
  const fresh = state.path === path;
  return {
    data: fresh ? state.data : undefined,
    error: fresh ? state.error : undefined,
    loading: Boolean(path) && !(fresh && (state.data !== undefined || state.error)),
    reload,
  };
}
