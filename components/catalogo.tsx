'use client';

import { createContext, useContext, type ReactNode } from 'react';
import { useApi } from '@/lib/use-api';
import type { Catalog } from '@/lib/types';

const CatalogContext = createContext<Catalog | null>(null);

/** Rubric, subjects, levels and options come from the backend (`GET /catalog`). */
export function CatalogProvider({ children }: { children: ReactNode }) {
  const { data } = useApi<Catalog>('/catalog');
  return <CatalogContext.Provider value={data ?? null}>{children}</CatalogContext.Provider>;
}

export function useCatalog() {
  return useContext(CatalogContext);
}

export function emptyProposal(catalog: Catalog) {
  return Object.fromEntries(catalog.criteria.map(c => [c.key, '']));
}

/** Loading or error message for any backend query. */
export function LoadState({ loading, error, onRetry }: { loading?: boolean; error?: string; onRetry?: () => void }) {
  if (error) return <div className="card section" role="alert">
    <p>{error}</p>
    {onRetry && <button className="quiet section" onClick={onRetry}>Reintentar</button>}
  </div>;
  if (loading) return <p className="section" role="status">Cargando…</p>;
  return null;
}
