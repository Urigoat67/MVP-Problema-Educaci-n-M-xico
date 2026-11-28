'use client';

import { useState, type FormEvent } from 'react';
import { api } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import { useAuth } from './auth-provider';
import { ChallengeForm } from './banco-retos';
import type { Activity } from '@/lib/classroom';
import type { Challenge, Group, Student } from '@/lib/types';
import { LoadState, useCatalog } from './catalogo';
import { TeacherActivity } from './actividad-docente';
import { ClassPanel } from './clase-panel';
import { IllustrativeVideo } from './video-ilustrativo';
import { SchoolBoard } from './tableros';

type View = 'classes' | 'class' | 'bank' | 'prepare' | 'activity' | 'performance';

export function Teacher() {
  const catalog = useCatalog();
  const { user } = useAuth();
  const [view, setView] = useState<View>('classes');
  const [groupId, setGroupId] = useState<number>();
  const [challengeId, setChallengeId] = useState<number>();
  const [activity, setActivity] = useState<Activity>();
  const [mode, setMode] = useState<string>();
  const [teamCount, setTeamCount] = useState(2);
  const [assignments, setAssignments] = useState<Record<number, number>>({});
  const [error, setError] = useState('');

  const groups = useApi<Group[]>('/grupos');
  const challenges = useApi<Challenge[]>('/challenges');
  const group = groups.data?.find(g => g.id === groupId) ?? groups.data?.[0];
  const roster = useApi<Student[]>(group ? `/grupos/${group.id}/alumnos` : null);
  const challenge = challenges.data?.find(c => c.id === challengeId) ?? challenges.data?.[0];
  const students = roster.data ?? [];
  const individual = (mode ?? catalog?.modes[1]) === catalog?.modes[0];

  function changeGroup(id: number) {
    setGroupId(id);
    setAssignments({});
    setError('');
  }

  function teamFor(student: Student, index: number) {
    return assignments[student.id] ?? Math.floor(index * teamCount / Math.max(1, students.length)) + 1;
  }

  function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!group || !challenge) return;
    const data = new FormData(event.currentTarget);
    const participants = individual
      ? students.map((s, index) => ({ id: index + 1, name: s.nombre_completo, members: [] }))
      : Array.from({ length: teamCount }, (_, index) => ({
          id: index + 1, name: `Equipo ${index + 1}`,
          members: students.filter((s, i) => teamFor(s, i) === index + 1).map(s => s.nombre_completo),
        })).filter(team => team.members.length);
    if (!participants.length) {
      setError('Asigna al menos un alumno a un equipo.');
      return;
    }
    setActivity({
      id: crypto.randomUUID(), challenge, group: group.nombre, time: String(data.get('time')),
      instructions: String(data.get('instructions')).trim(),
      evaluationGuidance: String(data.get('evaluationGuidance')).trim(), rounds: Number(data.get('rounds')),
      aid: String(data.get('aid')), participants,
    });
    setError('');
    setView('activity');
  }

  return <>
    {view !== 'activity' && <>
      <p className="eyebrow">Portal docente</p><h1>{view === 'performance' ? 'Seguimiento de mis grupos' : 'Mis clases'}</h1>
      <div className="tabs" role="group" aria-label="Vistas docentes">
        <button aria-pressed={view === 'classes'} onClick={() => setView('classes')}>Clases</button>
        <button aria-pressed={view === 'bank'} onClick={() => setView('bank')}>Banco de problemas</button>
        <button aria-pressed={view === 'prepare'} onClick={() => setView('prepare')}>Preparar actividad</button>
        <button aria-pressed={view === 'performance'} onClick={() => setView('performance')}>Desempeño</button>
        {activity && <button onClick={() => setView('activity')}>Volver a la actividad</button>}
      </div>
      {view === 'performance' && <SchoolBoard source="teacher" />}
      {view === 'classes' && <>
        <LoadState loading={groups.loading} error={groups.error} onRetry={groups.reload} />
        {groups.data?.length === 0 && <p>Aún no tienes grupos asignados.</p>}
        <div className="stack">{groups.data?.map(g =>
          <article className="card row" key={g.id}><div><p className="eyebrow">{g.schedule ?? 'Sin horario'} · {g.nombre}</p>
            <h2>{g.subject ?? 'Clase sin materia'}</h2><p>{g.student_count} alumnos</p></div>
            <div className="tool-row">
              <button className="quiet" onClick={() => { changeGroup(g.id); setView('class'); }}>Lecciones y reels</button>
              <button className="action" onClick={() => { changeGroup(g.id); setView('prepare'); }}>Preparar actividad</button>
            </div></article>
        )}</div>
      </>}
      {view === 'class' && group && <>
        <button className="quiet" onClick={() => setView('classes')}>Volver a mis clases</button>
        <div className="section"><ClassPanel key={group.id} group={group} manage /></div>
      </>}
      {view === 'bank' && <>
        {user?.plantel_id != null && <ChallengeForm onCreated={created => { challenges.reload(); setChallengeId(created.id); }} />}
        <LoadState loading={challenges.loading} error={challenges.error} onRetry={challenges.reload} />
        {error && <p className="form-error section" role="alert">{error}</p>}
        <div className="grid two section">{challenges.data?.map(c =>
          <article className="card" key={c.id}><p className="eyebrow">{c.subjects.join(' + ')}
            {c.plantel_id != null && <span className="status delivered bank-badge">De mi escuela</span>}</p>
            <h2>{c.title}</h2><p>{c.statement}</p>
            <div className="tool-row">
              <button className="action" onClick={() => { setChallengeId(c.id); setView('prepare'); }}>Elegir problema</button>
              {c.plantel_id != null && c.created_by === user?.id && <button className="quiet action-inline" onClick={async () => {
                if (!window.confirm(`¿Quitar «${c.title}» del banco de tu escuela?`)) return;
                try { await api(`/challenges/${c.id}`, { method: 'DELETE' }); setError(''); challenges.reload(); }
                catch (e) { setError(e instanceof Error ? e.message : 'No se pudo quitar el reto.'); }
              }}>Quitar</button>}
            </div></article>
        )}</div>
      </>}
      {view === 'prepare' && (!catalog || !group || !challenge
        ? <LoadState loading={groups.loading || challenges.loading} error={groups.error ?? challenges.error ?? (groups.data?.length === 0 ? 'Necesitas un grupo asignado para preparar actividades.' : undefined)} />
        : <div className="grid two">
          <form className="card form" onSubmit={prepare}>
            <h2>Configura la actividad</h2>
            <label>Grupo<select value={group.id} onChange={event => changeGroup(Number(event.target.value))}>
              {groups.data?.map(g => <option key={g.id} value={g.id}>{g.nombre}{g.subject ? ` · ${g.subject}` : ''}</option>)}</select></label>
            <label>Problema del banco<select value={challenge.id} onChange={event => setChallengeId(Number(event.target.value))}>
              {challenges.data?.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></label>
            <label>Modalidad<select value={mode ?? catalog.modes[1]} onChange={event => { setMode(event.target.value); setError(''); }}>
              {catalog.modes.map(m => <option key={m}>{m}</option>)}</select></label>
            {!individual && <fieldset className="team-assignment">
              <legend>Asignar alumnos a equipos</legend>
              <label>Número de equipos<select value={teamCount} onChange={event => { setTeamCount(Number(event.target.value)); setAssignments({}); setError(''); }}>
                {[2, 3, 4].map(count => <option key={count}>{count}</option>)}
              </select></label>
              <LoadState loading={roster.loading} error={roster.error} />
              {students.map((s, index) => <label className="assignment-row" key={s.id}>{s.nombre_completo}
                <select value={teamFor(s, index)} onChange={event => {
                  const team = Number(event.target.value);
                  setAssignments(previous => ({ ...previous, [s.id]: team }));
                }}>
                  <option value={0}>Sin equipo</option>
                  {Array.from({ length: teamCount }, (_, team) => <option key={team} value={team + 1}>Equipo {team + 1}</option>)}
                </select>
              </label>)}
            </fieldset>}
            <div className="grid two">
              <label>Hora de inicio<input name="time" type="time" defaultValue={group.schedule?.slice(0, 5) ?? '10:00'} required /></label>
              <label>Rondas<select name="rounds" defaultValue="1"><option>1</option><option>2</option><option>3</option></select></label>
            </div>
            <label>Ayuda permitida<select name="aid" defaultValue={catalog.aids[catalog.aids.length - 1]?.key}>
              {catalog.aids.map(a => <option key={a.key} value={a.key}>{a.name}</option>)}</select></label>
            <label>Instrucciones<textarea name="instructions" rows={2} placeholder="Describe cómo se trabajará el reto" /></label>
            <label>Orientación para la evaluación con IA
              <textarea name="evaluationGuidance" maxLength={600} rows={2} placeholder="Opcional: por ejemplo, pide que justifiquen sus unidades" />
            </label>
            <button className="action" disabled={roster.loading}>Iniciar reto</button>
            {error && <p role="alert">{error}</p>}
          </form>
          <aside className="card"><p className="eyebrow">{challenge.subjects.join(' + ')}</p><h2>{challenge.title}</h2><p>{challenge.statement}</p>
            <IllustrativeVideo key={challenge.id} type="challenge" id={challenge.id} compact /></aside>
        </div>)}
    </>}
    {activity && <div hidden={view !== 'activity'}>
      <TeacherActivity key={activity.id} activity={activity} onBack={() => setView('classes')} />
    </div>}
  </>;
}
