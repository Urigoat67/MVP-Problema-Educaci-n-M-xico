'use client';

import { useState } from 'react';
import { useApi } from '@/lib/use-api';
import type { Challenge, Group, RankingRow, StudentProfile } from '@/lib/types';
import { useAuth } from './auth-provider';
import { LoadState, useCatalog } from './catalogo';
import { ClassPanel } from './clase-panel';
import { StudentChallenge } from './reto-evaluado';
import { StudentBoard } from './tableros';

type View = 'Mi tablero' | 'Mis clases' | 'Materias' | 'Retos' | 'Mi avance';
const views: View[] = ['Mi tablero', 'Mis clases', 'Materias', 'Retos', 'Mi avance'];

export function Student() {
  const user = useAuth().user!;
  const catalog = useCatalog();
  const firstName = user.nombre_completo.split(' ')[0];
  const [view, setView] = useState<View>('Mi tablero');
  const [subject, setSubject] = useState('Todas');
  const [rankingSubject, setRankingSubject] = useState('General');
  const [activeSlug, setActiveSlug] = useState<string>();
  const [version, setVersion] = useState(0);

  const challenges = useApi<Challenge[]>('/challenges');
  const groups = useApi<Group[]>(view === 'Mis clases' && user.plantel_id !== null ? '/grupos' : null);
  const profile = useApi<StudentProfile>(`/analytics/students/me?v=${version}`);
  const ranking = useApi<RankingRow[]>(view === 'Mi avance'
    ? `/analytics/students/me/ranking?v=${version}${rankingSubject === 'General' ? '' : `&subject=${encodeURIComponent(rankingSubject)}`}`
    : null);

  const done = new Set(profile.data?.completed_challenges ?? []);
  const active = challenges.data?.find(c => c.slug === activeSlug);
  const me = ranking.data?.find(r => r.me);

  function card(c: Challenge) {
    return <article className="card" key={c.id}>
      <p className="eyebrow">{c.subjects.join(' + ')}</p><h2>{c.title}</h2>
      <p>{done.has(c.id) ? '✓ Ya lo resolviste' : c.subjects.length > 1 ? 'Reto multidisciplinario' : 'Práctica'}</p>
      <button className="action" onClick={() => setActiveSlug(c.slug)}>{done.has(c.id) ? 'Volver a practicar' : 'Abrir reto'}</button>
    </article>;
  }

  return <>
    <nav className="tabs" aria-label="Secciones del alumno">
      {views.map(item => <button key={item} aria-pressed={view === item && !active}
        onClick={() => { setView(item); setActiveSlug(undefined); }}>{item}</button>)}
    </nav>
    {active ? <>
      <button className="quiet" onClick={() => setActiveSlug(undefined)}>Volver a {view.toLowerCase()}</button>
      <StudentChallenge key={active.id} challenge={active} firstName={firstName} onEvaluated={() => setVersion(v => v + 1)} />
    </> : view === 'Mi tablero' ? <>
      <section className="hero"><p className="eyebrow">{profile.data?.group ?? user.school_name ?? 'Aula de Retos'}</p>
        <h1>¡Hola, {firstName}!</h1>
        {profile.data && <p>Vas en nivel <strong>{profile.data.level}</strong>{profile.data.focus_area && <> · hoy toca reforzar {profile.data.focus_area.name.toLowerCase()}</>}.</p>}
        {profile.data?.suggested_challenge && <button className="action light" onClick={() => setActiveSlug(profile.data!.suggested_challenge!.slug)}>
          Reto recomendado: {profile.data.suggested_challenge.title}
        </button>}
      </section>
      <LoadState loading={profile.loading} error={profile.error} onRetry={profile.reload} />
      {profile.data && <section className="grid two section">
        <div className="card"><h2>Mis metas</h2>{profile.data.goals.length ? <ul>{profile.data.goals.map(g => <li key={g}>{g}</li>)}</ul> : <p>Resuelve tu primer reto para recibir metas.</p>}</div>
        <div className="card"><h2>Consejos para mí</h2>{profile.data.recommendations.length ? <ul>{profile.data.recommendations.map(r => <li key={r}>{r}</li>)}</ul> : <p>Aún no hay consejos.</p>}</div>
      </section>}
    </> : view === 'Mis clases' ? <>
      <h1>Mis clases</h1>
      <p>Videos y lecciones de cada clase. Puedes volver a verlos cuando quieras.</p>
      {user.plantel_id === null && <p className="card section">Únete a una escuela para ver las clases y lecciones de tu grupo.</p>}
      <LoadState loading={groups.loading} error={groups.error} onRetry={groups.reload} />
      {groups.data?.length === 0 && <p className="section">Aún no estás inscrito en ningún grupo.</p>}
      <div className="stack section">{groups.data?.map(g => <div className="card" key={g.id}><ClassPanel group={g} /></div>)}</div>
    </> : view === 'Mi avance' ? <>
      <StudentBoard key={version} onOpenChallenge={setActiveSlug} />
      <section className="card section">
        <div className="row"><div><p className="eyebrow">{profile.data?.group}</p><h2>Clasificación de mi grupo</h2></div>
          {me && <div className="position"><strong>{me.position}.º lugar</strong><span>{Math.round(me.points)} puntos</span></div>}</div>
        <div className="tabs" role="group" aria-label="Clasificación por materia">
          {['General', ...(catalog?.subjects ?? [])].map(item => <button key={item} aria-pressed={rankingSubject === item} onClick={() => setRankingSubject(item)}>{item}</button>)}
        </div>
        <LoadState loading={ranking.loading} error={ranking.error} />
        {ranking.data && <div className="table-wrap"><table><thead><tr><th scope="col">Lugar</th><th scope="col">Nombre</th><th scope="col">Puntos</th></tr></thead>
          <tbody>{ranking.data.map((r, i) => <tr key={i} className={r.me ? 'highlight' : undefined}>
            <td>{r.position}.º</td><th scope="row">{r.name}{r.me && ' · Tú'}</th><td>{Math.round(r.points)}</td></tr>)}</tbody></table></div>}
        <p className="grafica-nota">Tus compañeros aparecen solo con sus iniciales.</p>
      </section>
    </> : <>
      <h1>{view === 'Materias' ? 'Mis materias' : 'Elige tu próximo reto'}</h1>
      {view === 'Materias' && <div className="tabs" role="group" aria-label="Filtrar por materia">
        {['Todas', ...(catalog?.subjects ?? [])].map(item => <button key={item} aria-pressed={subject === item} onClick={() => setSubject(item)}>{item}</button>)}
      </div>}
      <LoadState loading={challenges.loading} error={challenges.error} onRetry={challenges.reload} />
      <div className="grid two section">{(challenges.data ?? [])
        .filter(c => view !== 'Materias' || subject === 'Todas' || c.subjects.includes(subject))
        .map(card)}</div>
    </>}
  </>;
}
