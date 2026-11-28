'use client';

import { createContext, useContext, type ReactNode } from 'react';
import { useApi } from '@/lib/api';
import type { Catalogo } from '@/lib/tipos';

const Contexto = createContext<Catalogo | null>(null);

/** Rúbrica, materias, niveles y opciones vienen del backend (`GET /catalogo`). */
export function CatalogoProvider({ children }: { children: ReactNode }) {
  const { datos } = useApi<Catalogo>('/catalogo');
  return <Contexto.Provider value={datos ?? null}>{children}</Contexto.Provider>;
}

export function useCatalogo() {
  return useContext(Contexto);
}

export function propuestaVacia(catalogo: Catalogo) {
  return Object.fromEntries(catalogo.criterios.map(c => [c.clave, '']));
}

/** Mensaje de carga o error para cualquier consulta al backend. */
export function Estado({ cargando, error, onReintentar }: { cargando?: boolean; error?: string; onReintentar?: () => void }) {
  if (error) return <div className="card section" role="alert">
    <p>{error}</p>
    {onReintentar && <button className="quiet section" onClick={onReintentar}>Reintentar</button>}
  </div>;
  if (cargando) return <p className="section" role="status">Cargando…</p>;
  return null;
}
