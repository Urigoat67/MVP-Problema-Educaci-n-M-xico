'use client';

import { useCallback, useEffect, useState } from 'react';

// Todo el contenido de la plataforma se obtiene del backend FastAPI.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';
const PREFIJO = '/api/v1';
const CLAVE_TOKEN = 'aula-retos-token';

export function leerToken() {
  try { return window.localStorage.getItem(CLAVE_TOKEN); } catch { return null; }
}
export function guardarToken(token: string | null) {
  try {
    if (token) window.localStorage.setItem(CLAVE_TOKEN, token);
    else window.localStorage.removeItem(CLAVE_TOKEN);
  } catch { /* sin almacenamiento: la sesión dura lo que la pestaña */ }
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

type Opciones = { method?: string; json?: unknown; form?: Record<string, string> };

export async function api<T>(ruta: string, { method, json, form }: Opciones = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = leerToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  if (form) body = new URLSearchParams(form);

  let respuesta: Response;
  try {
    respuesta = await fetch(`${API_URL}${PREFIJO}${ruta}`, { method: method ?? (body ? 'POST' : 'GET'), headers, body });
  } catch {
    throw new ApiError('No se pudo conectar con el servidor de Aula de Retos.', 0);
  }
  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    const detalle = datos?.detail;
    const mensaje = typeof detalle === 'string' ? detalle
      : Array.isArray(detalle) ? detalle.map((d: { msg?: string }) => d.msg).filter(Boolean).join(' ')
      : 'La solicitud no se completó.';
    throw new ApiError(mensaje || 'La solicitud no se completó.', respuesta.status);
  }
  return datos as T;
}

/** Carga `ruta` (o nada si es null) y permite recargar. */
export function useApi<T>(ruta: string | null) {
  const [estado, setEstado] = useState<{ ruta: string | null; datos?: T; error?: string }>({ ruta: null });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!ruta) return;
    let vigente = true;
    api<T>(ruta)
      .then(datos => { if (vigente) setEstado({ ruta, datos }); })
      .catch((e: Error) => { if (vigente) setEstado({ ruta, error: e.message }); });
    return () => { vigente = false; };
  }, [ruta, version]);

  const recargar = useCallback(() => setVersion(v => v + 1), []);
  const actual = estado.ruta === ruta;
  return {
    datos: actual ? estado.datos : undefined,
    error: actual ? estado.error : undefined,
    cargando: Boolean(ruta) && !(actual && (estado.datos !== undefined || estado.error)),
    recargar,
  };
}
