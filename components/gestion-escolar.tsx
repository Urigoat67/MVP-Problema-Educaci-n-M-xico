'use client';

import { useState, type FormEvent } from 'react';
import { api, type AuthUser } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import type { Group } from '@/lib/types';
import { useAuth } from './auth-provider';
import { ExcelUpload, RosterDownload } from './carga-excel';
import { LoadState, useCatalog } from './catalogo';

/** Director: create groups and assign their teacher (POST/PATCH /grupos). */
export function SchoolManagement() {
  const { user } = useAuth();
  const catalog = useCatalog();
  const groups = useApi<Group[]>('/grupos');
  const teachers = useApi<AuthUser[]>('/users?rol=docente');
  const [status, setStatus] = useState<{ ok: boolean; text: string }>();
  const [saving, setSaving] = useState(false);

  const teacherName = (id?: number | null) => teachers.data?.find(t => t.id === id)?.nombre_completo ?? 'Por asignar';
  const done = (ok: boolean, text: string) => setStatus({ ok, text });

  async function createGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.plantel_id == null) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const teacher = Number(data.get('docente_id'));
    setSaving(true);
    try {
      const created = await api<Group>('/grupos', { json: {
        plantel_id: user.plantel_id,
        nombre: String(data.get('nombre')).trim(),
        grado: String(data.get('grado')) || null,
        subject: String(data.get('subject')) || null,
        schedule: String(data.get('schedule')).trim() || null,
        docente_id: teacher || null,
      } });
      form.reset();
      groups.reload();
      done(true, `Grupo ${created.nombre} creado.`);
    } catch (e) {
      done(false, e instanceof Error ? e.message : 'No se pudo crear el grupo.');
    } finally {
      setSaving(false);
    }
  }

  async function assign(group: Group, docenteId: number) {
    try {
      await api(`/grupos/${group.id}`, { method: 'PATCH', json: { docente_id: docenteId || null } });
      groups.reload();
      done(true, `${group.nombre}: docente ${docenteId ? teacherName(docenteId) : 'por asignar'}.`);
    } catch (e) {
      done(false, e instanceof Error ? e.message : 'No se pudo asignar el docente.');
    }
  }

  const refresh = () => { groups.reload(); teachers.reload(); };

  return <>
  <div className="grid two section">
    <ExcelUpload role="alumno" onImported={refresh} />
    <ExcelUpload role="docente" onImported={refresh} />
  </div>
  <RosterDownload />
  <div className="grid two section">
    <form className="card form" onSubmit={createGroup}>
      <h2>Crear grupo</h2>
      <div className="grid two">
        <label>Grado<select name="grado" defaultValue="">
          <option value="">Sin grado</option>
          {['1°', '2°', '3°', '4°', '5°', '6°'].map(grade => <option key={grade}>{grade}</option>)}
        </select></label>
        <label>Nombre<input name="nombre" required maxLength={100} placeholder="5° B" /></label>
      </div>
      <label>Materia<select name="subject" defaultValue="">
        <option value="">Sin materia</option>
        {(catalog?.subjects ?? []).map(subject => <option key={subject}>{subject}</option>)}
      </select></label>
      <label>Horario <span className="eyebrow">Opcional</span><input name="schedule" maxLength={30} placeholder="Lun y mié 10:00" /></label>
      <label>Docente<select name="docente_id" defaultValue="">
        <option value="">Por asignar</option>
        {teachers.data?.map(t => <option key={t.id} value={t.id}>{t.nombre_completo}</option>)}
      </select></label>
      <button className="action" disabled={saving}>{saving ? 'Creando…' : 'Crear grupo'}</button>
      {status && <p className={status.ok ? 'callout' : 'form-error'} role={status.ok ? 'status' : 'alert'}>{status.text}</p>}
    </form>
    <section className="card">
      <h2>Grupos y docentes</h2>
      <LoadState loading={groups.loading || teachers.loading} error={groups.error ?? teachers.error}
        onRetry={() => { groups.reload(); teachers.reload(); }} />
      {groups.data?.length === 0 && <p>Aún no hay grupos. Crea el primero.</p>}
      {groups.data && groups.data.length > 0 && <div className="table-wrap"><table>
        <thead><tr><th>Grupo</th><th>Materia</th><th>Alumnos</th><th>Docente</th></tr></thead>
        <tbody>{groups.data.map(g => <tr key={g.id}>
          <th scope="row">{g.nombre}</th><td>{g.subject ?? '—'}</td><td>{g.student_count}</td>
          <td><select aria-label={`Docente de ${g.nombre}`} value={g.docente_id ?? ''} onChange={e => void assign(g, Number(e.target.value))}>
            <option value="">Por asignar</option>
            {teachers.data?.map(t => <option key={t.id} value={t.id}>{t.nombre_completo}</option>)}
          </select></td>
        </tr>)}</tbody>
      </table></div>}
      {teachers.data?.length === 0 && <p className="hint section">No hay docentes. Compárteles el código de tu escuela para que se registren.</p>}
    </section>
  </div>
  </>;
}
