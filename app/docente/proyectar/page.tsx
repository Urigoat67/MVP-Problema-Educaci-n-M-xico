import Link from 'next/link';
import { Suspense } from 'react';
import { ProjectionFromQuery } from './projection-from-query';

export default function Projection() {
  return <main className="projection">
    <Link className="projection-back" href="/docente">Portal docente</Link>
    <Suspense><ProjectionFromQuery /></Suspense>
  </main>;
}
