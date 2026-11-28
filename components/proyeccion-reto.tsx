'use client';

import { useApi } from '@/lib/use-api';
import type { Challenge } from '@/lib/types';
import { LiveProjection } from './proyeccion-en-vivo';

/** Projected challenge (loaded from the backend) with the live comparison of the activity. */
export function ChallengeProjection({ slug, activityId, round }: { slug: string | null; activityId: string | null; round: string }) {
  const { data: challenge, error, loading } = useApi<Challenge>(slug ? `/challenges/${encodeURIComponent(slug)}` : null);

  if (!slug || error) return <section className="projection-body">
    <h1>Elige un reto en Docente</h1><p>{error ?? 'Abre una actividad y selecciona «Proyectar».'}</p>
  </section>;
  if (loading || !challenge) return <section className="projection-body"><p role="status">Cargando…</p></section>;

  return <section className="projection-body">
    <p className="eyebrow">{challenge.subjects.join(' + ')}{!activityId && ` · Ronda ${round}`}</p>
    <h1>{challenge.title}</h1><p>{challenge.statement}</p>
    {activityId && <LiveProjection id={activityId} />}
  </section>;
}
