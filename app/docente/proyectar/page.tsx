import Link from 'next/link';
import { ChallengeProjection } from '@/components/proyeccion-reto';

export default async function Projection({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  const slug = typeof query.reto === 'string' && /^[a-z0-9-]{1,60}$/.test(query.reto) ? query.reto : null;
  const round = typeof query.ronda === 'string' && /^[1-3]$/.test(query.ronda) ? query.ronda : '1';
  const id = typeof query.actividad === 'string' && /^[a-f0-9-]{36}$/.test(query.actividad) ? query.actividad : null;

  return <main className="projection">
    <Link className="projection-back" href="/docente">Portal docente</Link>
    <ChallengeProjection slug={slug} activityId={id} round={round} />
  </main>;
}
