'use client';

import { useSearchParams } from 'next/navigation';
import { ChallengeProjection } from '@/components/proyeccion-reto';

/** Reads ?reto= / ?ronda= / ?actividad= on the client (static export). */
export function ProjectionFromQuery() {
  const query = useSearchParams();
  const reto = query.get('reto');
  const ronda = query.get('ronda');
  const actividad = query.get('actividad');
  const slug = reto && /^[a-z0-9-]{1,60}$/.test(reto) ? reto : null;
  const round = ronda && /^[1-3]$/.test(ronda) ? ronda : '1';
  const id = actividad && /^[a-f0-9-]{36}$/.test(actividad) ? actividad : null;
  return <ChallengeProjection slug={slug} activityId={id} round={round} />;
}
