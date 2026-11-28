'use client';

import { useCallback, useEffect, useState } from 'react';
import { api } from './api';

/** Loads `path` under /api/v1 (nothing when null) and exposes a reload. */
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
