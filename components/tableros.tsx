'use client';

import { useState } from 'react';
import { useApi } from '@/lib/use-api';
import type { GroupDashboard, Overview, SchoolDashboard, StudentProfile, StudentRow } from '@/lib/types';
import { LoadState, useCatalog } from './catalogo';
import { Bars, Distribution, Evolution, Kpi, RiskBadge, Trend } from './graficas';

const pts = (v: number | null) => v === null ? '—' : `${Math.round(v)} / 100`;

function OverviewBlock({ data }: { data: Overview }) {
  const catalog = useCatalog();
  return <>
    <section className="grid four section" aria-label="Indicadores">
      <Kpi title="Nivel actual" value={data.level} detail={`Puntaje promedio ${pts(data.score)}`} />
      <Kpi title="Participación" value={`${Math.round(data.participation)} %`} detail="Retos entregados en el último periodo" />
      <Kpi title="Tendencia" value={data.trend === null ? '—' : `${data.trend > 0 ? '+' : ''}${data.trend.toFixed(1)}`} detail="Puntos por periodo" />
      <Kpi title="Atención prioritaria" value={String(data.at_risk)} detail={`de ${data.students} alumnos`} />
    </section>
    <section className="grid two section">
      <div className="card"><Evolution periods={data.periods} /></div>
      <div className="card stack">
        {catalog && <Distribution distribution={data.level_distribution} levels={catalog.levels.map(l => l.name)} />}
        {data.strategy && <aside className="callout"><strong>Estrategia sugerida</strong><p>{data.strategy}</p></aside>}
      </div>
    </section>
    <section className="grid two section">
      <div className="card"><Bars title="Habilidades (rúbrica)" items={data.skills} /></div>
      <div className="card"><Bars title="Materias" items={data.subjects} /></div>
    </section>
  </>;
}

function StudentTable({ rows, showGroup, onSelect }: { rows: StudentRow[]; showGroup?: boolean; onSelect: (id: number) => void }) {
  return <div className="table-wrap"><table>
    <thead><tr>
      <th scope="col">Alumno</th>{showGroup && <th scope="col">Grupo</th>}
      <th scope="col">Situación</th><th scope="col">Nivel</th><th scope="col">Puntaje</th>
      <th scope="col">Participación</th><th scope="col">Reforzar</th><th scope="col">Alertas</th>
    </tr></thead>
    <tbody>{rows.map(r => <tr key={`${r.group_id}-${r.student_id}`}>
      <th scope="row"><button className="quiet" onClick={() => onSelect(r.student_id)}>{r.name}</button></th>
      {showGroup && <td>{r.group}</td>}
      <td><RiskBadge risk={r.risk} /></td><td>{r.level}</td><td>{pts(r.score)}</td>
      <td>{Math.round(r.participation)} %</td><td>{r.focus_area ?? '—'}</td>
      <td className="alertas">{r.alerts.map(a => a.message).join(' ')}</td>
    </tr>)}</tbody>
  </table></div>;
}

/** Director (`school`) or teacher (`teacher`) dashboard with drill-down to groups and students. */
export function SchoolBoard({ source }: { source: 'school' | 'teacher' }) {
  const [groupId, setGroupId] = useState<number>();
  const [studentId, setStudentId] = useState<number>();
  const { data, error, loading, reload } = useApi<SchoolDashboard>(`/analytics/${source}`);

  if (studentId) return <StudentBoard studentId={studentId} onBack={() => setStudentId(undefined)} />;
  if (groupId) return <GroupBoard groupId={groupId} onBack={() => setGroupId(undefined)} onStudent={setStudentId} />;
  if (!data) return <LoadState loading={loading} error={error} onRetry={reload} />;

  return <div className="performance">
    <p className="eyebrow">{data.title}</p>
    {source === 'school' ? <h1>Desempeño escolar</h1> : <h2>Desempeño de mis alumnos</h2>}
    <p>{data.students} alumnos · {data.groups.length} grupos. {data.note}</p>
    <OverviewBlock data={data} />
    <section className="card section">
      <h2>Grupos</h2><p>Selecciona un grupo para ver a sus alumnos.</p>
      <div className="table-wrap"><table>
        <thead><tr><th scope="col">Grupo</th><th scope="col">Docente</th><th scope="col">Alumnos</th><th scope="col">Nivel</th>
          <th scope="col">Puntaje</th><th scope="col">Participación</th><th scope="col">Tendencia</th><th scope="col">Prioritarios</th></tr></thead>
        <tbody>{data.groups.map(g => <tr key={g.group_id}>
          <th scope="row"><button className="quiet" onClick={() => setGroupId(g.group_id)}>{g.name}</button></th>
          <td>{g.teacher ?? '—'}</td><td>{g.students}</td><td>{g.level}</td><td>{pts(g.score)}</td>
          <td>{Math.round(g.participation)} %</td><td><Trend value={g.trend} /></td><td>{g.at_risk}</td>
        </tr>)}</tbody>
      </table></div>
    </section>
    {data.priority.length > 0 && <section className="card section">
      <h2>Alumnos que requieren atención</h2>
      <p>Ordenados por prioridad. Revisa cada caso antes de definir un apoyo.</p>
      <StudentTable rows={data.priority} showGroup onSelect={setStudentId} />
    </section>}
  </div>;
}

export function GroupBoard({ groupId, onBack, onStudent }: { groupId: number; onBack: () => void; onStudent: (id: number) => void }) {
  const { data, error, loading, reload } = useApi<GroupDashboard>(`/analytics/groups/${groupId}`);
  return <div className="performance">
    <button className="quiet" onClick={onBack}>Volver al resumen</button>
    {data ? <>
      <p className="eyebrow section">{data.group.teacher ?? 'Sin docente asignado'}</p>
      <h2>Grupo {data.group.name}</h2>
      <OverviewBlock data={data} />
      <section className="card section">
        <h2>Alumnos</h2><p>Selecciona un nombre para ver su análisis individual.</p>
        <StudentTable rows={data.rows} onSelect={onStudent} />
      </section>
    </> : <LoadState loading={loading} error={error} onRetry={reload} />}
  </div>;
}

/** Individual analysis. Without `studentId` it is the student's own dashboard. */
export function StudentBoard({ studentId, onBack, onOpenChallenge }: {
  studentId?: number;
  onBack?: () => void;
  onOpenChallenge?: (slug: string) => void;
}) {
  const own = studentId === undefined;
  const { data, error, loading, reload } = useApi<StudentProfile>(own ? '/analytics/students/me' : `/analytics/students/${studentId}`);
  return <div className="performance">
    {onBack && <button className="quiet" onClick={onBack}>Volver</button>}
    {data ? <>
      <p className="eyebrow section">{data.group ?? 'Sin grupo'}</p>
      <div className="row"><h2>{own ? 'Mi avance' : data.name}</h2><RiskBadge risk={data.risk} /></div>
      <section className="grid four section" aria-label="Indicadores">
        <Kpi title={own ? 'Mi nivel' : 'Nivel actual'} value={data.level} detail={pts(data.score)} />
        <Kpi title="Participación" value={`${Math.round(data.participation)} %`} detail="Último periodo" />
        <Kpi title="Tendencia" value={data.trend === null ? '—' : `${data.trend > 0 ? '+' : ''}${data.trend.toFixed(1)}`} detail="Puntos por periodo" />
        <Kpi title={own ? 'Mi fortaleza' : 'Fortaleza'} value={data.strength ? `${Math.round(data.strength.current ?? 0)}` : '—'} detail={data.strength?.name ?? 'Sin datos'} />
      </section>
      <section className="grid two section">
        <div className="card"><Evolution periods={data.periods} title={own ? 'Cómo voy por periodo' : 'Evolución del puntaje'} /></div>
        <div className="card stack">
          {data.focus_area && <aside className="callout"><strong>{own ? 'Lo que voy a mejorar' : 'Área de mejora'}</strong>
            <p>{data.focus_area.name}: {Math.round(data.focus_area.current ?? 0)} / 100</p></aside>}
          {data.goals.length > 0 && <div><h3>{own ? 'Mis metas' : 'Metas sugeridas'}</h3><ul>{data.goals.map(g => <li key={g}>{g}</li>)}</ul></div>}
          {data.recommendations.length > 0 && <div><h3>{own ? 'Consejos para mí' : 'Recomendaciones'}</h3><ul>{data.recommendations.map(r => <li key={r}>{r}</li>)}</ul></div>}
          {own && data.suggested_challenge && onOpenChallenge && <button className="action" onClick={() => onOpenChallenge(data.suggested_challenge!.slug)}>
            Practicar: {data.suggested_challenge.title}
          </button>}
        </div>
      </section>
      <section className="grid two section">
        <div className="card"><Bars title={own ? 'Mis habilidades' : 'Habilidades (rúbrica)'} items={data.skills} /></div>
        <div className="card"><Bars title={own ? 'Mis materias' : 'Materias'} items={data.subjects} /></div>
      </section>
      {!own && data.alerts.length > 0 && <section className="card section"><h2>Alertas</h2>
        <ul>{data.alerts.map(a => <li key={a.type}>{a.message}</li>)}</ul></section>}
    </> : <LoadState loading={loading} error={error} onRetry={reload} />}
  </div>;
}
