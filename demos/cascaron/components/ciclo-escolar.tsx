'use client';

import { useState } from 'react';
import { assessmentPeriods, updateDemoSchool, useDemoSchool } from '@/lib/demo-school';
import type { Problem } from '@/lib/sample-data';

export function SchoolCycle({ groups, bank }: { groups: { id: string; name: string; students: string[] }[]; bank: Problem[] }) {
  const [status, setStatus] = useState('');
  const { assignments, submissions, challenges } = useDemoSchool();

  return <div className="grid two section">
    <form className="card form" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const group = groups.find(item => item.id === data.get('group'));
      const challenge = bank.find(item => item.id === data.get('challenge'));
      if (!group?.students.length || !challenge) { setStatus('Selecciona un grupo con alumnos y un reto.'); return; }
      const period = String(data.get('period'));
      if (assignments.some(item => item.group === group.id && item.period === period)) {
        setStatus('Ese grupo ya tiene una evaluación publicada para el periodo.');
        return;
      }
      const authored = challenges.find(item => item.id === challenge.id);
      updateDemoSchool(previous => ({ ...previous, assignments:[...previous.assignments, {
        id:crypto.randomUUID(), group:group.id, challenge:{id:challenge.id, title:challenge.title, subjects:challenge.subjects, prompt:challenge.prompt},
        reference:authored?.reference, criteria:authored?.criteria, guide:authored?.guide, kind:'Evaluación', period, students:group.students,
        instructions:String(data.get('instructions')).trim(),
      }] }));
      setStatus(`${period} publicado para ${group.name}.`);
    }}>
      <h2>Publicar evaluación</h2>
      <label>Periodo<select name="period">{assessmentPeriods.map(period => <option key={period}>{period}</option>)}</select></label>
      <label>Grupo<select name="group">{groups.map(group => <option key={group.id} value={group.id}>{group.name}</option>)}</select></label>
      <label>Reto de evaluación<select name="challenge">{bank.map(challenge => <option key={challenge.id} value={challenge.id}>{challenge.title}</option>)}</select></label>
      <label>Instrucciones<textarea name="instructions" rows={2} maxLength={600} /></label>
      <button className="action">Publicar evaluación</button>
      {status && <p role="status">{status}</p>}
    </form>
    <section className="card">
      <h2>Evaluaciones por periodo</h2>
      <ul>{assessmentPeriods.map(period => {
        const activities = assignments.filter(item => item.period === period && groups.some(group => group.id === item.group));
        return <li key={period} className="section"><strong>{period}</strong>
          {activities.length ? activities.map(item => <p key={item.id}>{groups.find(group => group.id === item.group)?.name} · {item.challenge.title} · {submissions.filter(entry => entry.activityId === item.id).length} entregas</p>) : <p>Pendiente de publicar</p>}
        </li>;
      })}</ul>
    </section>
  </div>;
}
