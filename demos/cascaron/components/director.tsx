'use client';

import { useState } from 'react';
import { assessmentPeriods, useDemoSchool } from '@/lib/demo-school';
import { PerformanceDashboard } from './desempeno';
import { SchoolManagement } from './gestion-escolar';

export function Director() {
  const [view, setView] = useState('Desempeño');
  const { assignments, submissions } = useDemoSchool();
  return <>
    <nav className="tabs" aria-label="Secciones de Dirección">
      {['Desempeño', 'Gestión escolar'].map(item =>
        <button key={item} aria-pressed={view === item} onClick={() => setView(item)}>{item}</button>)}
    </nav>
    {view === 'Desempeño' ? <>
      <PerformanceDashboard scope="school" />
      <section className="card section"><h2>Evaluaciones publicadas en esta demo</h2>
        <ul>{assessmentPeriods.map(period => {
          const published = assignments.filter(item => item.period === period);
          const count = submissions.filter(item => published.some(entry => entry.id === item.activityId)).length;
          return <li key={period}>{period} · {published.length} grupos · {count} entregas</li>;
        })}</ul>
      </section>
    </> : <>
      <h1>Gestión escolar</h1>
      <SchoolManagement />
    </>}
  </>;
}
