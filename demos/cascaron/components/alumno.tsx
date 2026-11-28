'use client';

import { useState } from 'react';
import { ReadingChallenge } from './reto-lectura';
import { assessmentPeriods, demoGroup, demoStudent, useDemoSchool } from '@/lib/demo-school';
import { readingChallenge } from '@/lib/student-reading';
import { problems, rankings, subjects, type Subject } from '@/lib/sample-data';

const studentProblems = [...problems, readingChallenge];

type View = 'Mi tablero' | 'Materias' | 'Retos' | 'Mi avance' | 'Evaluaciones';

export function Student() {
  const [view, setView] = useState<View>('Mi tablero');
  const [subject, setSubject] = useState<Subject | 'Todas'>('Todas');
  const [category, setCategory] = useState<Subject | 'General'>('General');
  const [active, setActive] = useState<string>();
  const { assignments, submissions } = useDemoSchool();
  const myAssignments = assignments.filter(item => item.group === demoGroup && item.students.includes(demoStudent));
  const assignment = myAssignments.find(item => item.id === active);
  const current = assignment?.challenge ?? studentProblems.find(item => item.id === active);
  const done = submissions.map(item => item.activityId);
  const rows = rankings.map(person => ({
    ...person,
    points: category === 'General' ? Object.values(person.scores).reduce((a, b) => a + b, 0) : person.scores[category],
  })).sort((a, b) => b.points - a.points);
  const myRow = rows.find(person => person.self)!;
  const place = (points: number) => rows.findIndex(person => person.points === points) + 1;

  function assignmentCards(kind: 'Clase' | 'Casa' | 'Evaluación') {
    return myAssignments.filter(item => item.kind === kind).map(item => <article className="card row" key={item.id}>
      <div><p className="eyebrow">{item.period ?? (kind === 'Casa' ? 'Práctica con tutor' : 'Actividad de clase')}</p><h2>{item.challenge.title}</h2></div>
      <button className="action" onClick={() => setActive(item.id)}>{done.includes(item.id) ? 'Revisar actividad' : 'Abrir actividad'}</button>
    </article>);
  }

  return <>
    <nav className="tabs" aria-label="Secciones del alumno">
      {(['Mi tablero', 'Materias', 'Retos', 'Evaluaciones', 'Mi avance'] as const).map(item =>
        <button key={item} aria-pressed={view === item && !current} onClick={() => {setView(item); setActive(undefined);}}>{item}</button>)}
    </nav>
    {current ? <>
      <button className="quiet" onClick={() => setActive(undefined)}>Volver a {view.toLowerCase()}</button>
      <ReadingChallenge key={active} challenge={current} assignment={assignment} />
    </> : view === 'Mi tablero' ? <>
      <section className="hero"><p className="eyebrow">6.º A</p><h1>¡Hola, Sofía!</h1><p>Tu reto de clase está listo.</p>
        <button className="action light" onClick={() => setActive('agua')}>Entrar al reto del agua</button></section>
      <section className="card row section"><div><p className="eyebrow">Matemáticas + Ciencias · 10:00–10:45</p><h2>El reto del agua</h2></div>
        <button className="action" onClick={() => setActive('agua')}>{done.includes('agua') ? 'Ver reto completado' : 'Abrir actividad'}</button></section>
      {myAssignments.some(item => item.kind === 'Clase') && <section className="stack section" aria-label="Actividades publicadas">{assignmentCards('Clase')}</section>}
      {myAssignments.some(item => item.kind === 'Casa') && <section className="stack section"><h2>Para hacer en casa con tu tutor</h2>{assignmentCards('Casa')}</section>}
    </> : view === 'Evaluaciones' ? <>
      <h1>Evaluaciones del ciclo</h1>
      <section className="stack section" aria-label="Evaluaciones publicadas">{assignmentCards('Evaluación')}</section>
      <section className="card section"><h2>Mis periodos</h2>
        <ul>{assessmentPeriods.map(period => {
          const item = myAssignments.find(entry => entry.period === period);
          const result = item && submissions.find(entry => entry.activityId === item.id);
          return <li key={period}>{period} · {result?.score !== undefined ? `${result.score}/10` : result ? 'Entregada' : item ? 'Disponible' : 'Pendiente'}</li>;
        })}</ul>
      </section>
    </> : view === 'Mi avance' ? <>
      <h1>Mi avance</h1>
      <section className="grid two section">
        <div className="card"><p className="eyebrow">Retos entregados</p><strong className="metric">{3 + done.length}</strong><p>Tu historial de ejemplo y los retos que entregaste en esta demo.</p></div>
        <div className="card"><h2>Explicar tus ideas</h2><p>Elige un dato y cuenta cómo lo usaste para llegar a tu respuesta.</p></div>
      </section>
      <section className="card section"><h2>Mi progreso por materia</h2>
        <div className="grid three section">{subjects.map(subject => {
          const work = submissions.filter(item => item.subjects.includes(subject));
          const lastAssessment = work.findLast(item => item.score !== undefined);
          return <article className="period-panel" key={subject}><h3>{subject}</h3><p>{work.length} entregas en esta demo</p>
            <p>{lastAssessment?.score !== undefined ? `Última evaluación: ${lastAssessment.score}/10` : 'Pendiente de evaluación'}</p>
            {lastAssessment?.feedback && <p>{lastAssessment.feedback}</p>}
          </article>;
        })}</div>
      </section>
      <section className="card section">
        <div className="row"><div><p className="eyebrow">6.º A · Puntos de ejemplo</p><h2>Clasificación de mi grupo</h2></div>
          <div className="position"><strong>{place(myRow.points)}.º lugar</strong><span>{myRow.points} puntos</span></div></div>
        <div className="tabs" role="group" aria-label="Clasificación por materia">
          {(['General', ...subjects] as const).map(item => <button key={item} aria-pressed={category === item} onClick={() => setCategory(item)}>{item}</button>)}
        </div>
        <div className="table-wrap"><table><thead><tr><th scope="col">Lugar</th><th scope="col">Nombre</th><th scope="col">Puntos</th></tr></thead>
          <tbody>{rows.map(person => <tr key={person.name} className={person.self ? 'highlight' : undefined}>
            <td>{place(person.points)}.º</td><th scope="row">{person.name}{person.self && ' · Tú'}</th><td>{person.points}</td></tr>)}</tbody></table></div>
      </section>
    </> : <>
      <h1>{view === 'Materias' ? 'Mis materias' : 'Elige tu próximo reto'}</h1>
      {view === 'Materias' && <div className="tabs" role="group" aria-label="Filtrar por materia">
        {(['Todas', ...subjects] as const).map(item => <button key={item} aria-pressed={subject === item} onClick={() => setSubject(item)}>{item}</button>)}
      </div>}
      <div className="grid two section">{studentProblems.filter(item => view === 'Materias'
        ? subject === 'Todas' || item.subjects.includes(subject) : item.id !== 'agua').map(item => <article className="card" key={item.id}>
          <p className="eyebrow">{item.subjects.join(' + ')}</p><h2>{item.title}</h2>
          <p>{item.id === 'agua' ? 'Actividad de clase' : item.subjects.length > 1 ? 'Reto multidisciplinario' : 'Práctica'}</p>
          <button className="action" onClick={() => setActive(item.id)}>Abrir reto</button></article>)}</div>
    </>}
  </>;
}
