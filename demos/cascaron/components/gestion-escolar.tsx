'use client';

import { useState } from 'react';
import { classroomGroups } from '@/lib/classroom';
import { optionalFile, updateDemoSchool, useDemoSchool, type SchoolDocument } from '@/lib/demo-school';
import { schoolGroups } from '@/lib/performance';
import { subjects, type Subject } from '@/lib/sample-data';

export function SchoolManagement() {
  const { groups, documents } = useDemoSchool();
  const [status, setStatus] = useState('');
  const [documentKind, setDocumentKind] = useState<SchoolDocument['kind']>('Estructura escolar');
  const [editGroup, setEditGroup] = useState('');
  const teachers = ['docente.demo', 'docente.apoyo.demo'];
  const initialGroups = schoolGroups.map(group => ({
    id:group.id, name:group.name, subject:classroomGroups.find(item => item.id === group.id)?.subject ?? 'Matemáticas',
    teacher:group.assignedToTeacher ? teachers[0] : '', students:group.students.map(student => student.name),
  }));
  const allGroups = [...initialGroups.filter(group => !groups.some(item => item.id === group.id)), ...groups]
    .sort((a, b) => a.name.localeCompare(b.name, 'es'));
  const current = allGroups.find(group => group.id === editGroup);

  return <>
    <div className="grid two section">
      <form className="card form" key={editGroup} onSubmit={event => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const grade = String(data.get('grade'));
        const section = String(data.get('section')).trim().toUpperCase();
        const id = current?.id ?? grade + section;
        if (!current && allGroups.some(item => item.id === id)) {
          setStatus('Ese grupo ya existe. Selecciona Editar grupo para cambiarlo.');
          return;
        }
        const students = [...new Set(String(data.get('students')).split(/\r?\n/).map(name => name.trim()).filter(Boolean))];
        const group = { id, name:current?.name ?? `${grade}.º ${section}`, teacher:String(data.get('teacher')),
          subject:data.get('subject') as Subject, students };
        updateDemoSchool(previous => ({ ...previous, groups:[...previous.groups.filter(item => item.id !== id), group] }));
        setStatus(`Grupo ${group.name} guardado con ${students.length} ${students.length === 1 ? 'alumno' : 'alumnos'}.`);
        if (!current) form.reset();
      }}>
        <h2>{current ? `Editar ${current.name}` : 'Crear grupo'}</h2>
        {!current && <div className="grid two">
          <label>Grado<select name="grade">{[1, 2, 3, 4, 5, 6].map(grade => <option key={grade}>{grade}</option>)}</select></label>
          <label>Sección<input name="section" required pattern="[A-Za-z]" maxLength={1} placeholder="C" /></label>
        </div>}
        <label>Docente<select name="teacher" defaultValue={current?.teacher ?? ''}><option value="">Por asignar</option>
          {teachers.map(teacher => <option key={teacher}>{teacher}</option>)}</select></label>
        <label>Materia de referencia<select name="subject" defaultValue={current?.subject}>{subjects.map(subject => <option key={subject}>{subject}</option>)}</select></label>
        <label>Lista de alumnos<textarea name="students" rows={4} maxLength={5000} defaultValue={current?.students.join('\n')} placeholder="Un nombre ficticio por línea" /></label>
        <div className="tool-row"><button className="action">Guardar grupo</button>
          {current && <button type="button" className="quiet" onClick={() => setEditGroup('')}>Volver a crear grupo</button>}</div>
      </form>
      <form className="card form" onSubmit={event => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const file = optionalFile(data, 'document');
        const excerpt = String(data.get('excerpt')).trim();
        if (!file && !excerpt) { setStatus('Selecciona un archivo o pega un fragmento.'); return; }
        updateDemoSchool(previous => ({ ...previous, documents:[...previous.documents, {
          id:crypto.randomUUID(), kind:documentKind, file, excerpt,
        }] }));
        form.reset();
        setStatus(`${documentKind} registrado en la demo.`);
      }}>
        <h2>Documentos institucionales</h2>
        <label>Tipo de documento<select value={documentKind} onChange={event => setDocumentKind(event.target.value as typeof documentKind)}>
          <option>Estructura escolar</option><option>Plan de estudios SEP</option>
        </select></label>
        <label>Archivo de referencia<input name="document" type="file" accept=".pdf,.docx,.txt,.csv,.xlsx" /></label>
        <label>{documentKind === 'Plan de estudios SEP' ? 'Fragmento del plan o metas de aprendizaje' : 'Notas de la estructura escolar'}
          <textarea name="excerpt" rows={4} maxLength={1600} /></label>
        <p>La demo registra el nombre del archivo. Pega las metas para que el docente pueda usarlas al preparar un reto.</p>
        <button className="action">Registrar documento</button>
      </form>
    </div>
    {status && <p className="callout section" role="status">{status}</p>}
    <div className="grid two section">
      <section className="card"><h2>Grupos y docentes</h2>
        <div className="table-wrap"><table><thead><tr><th>Grupo</th><th>Docente</th><th>Alumnos</th><th>Acción</th></tr></thead>
          <tbody>{allGroups.map(group => <tr key={group.id}><th scope="row">{group.name}</th><td>{group.teacher || 'Por asignar'}</td>
            <td>{group.students.length}</td><td><button className="quiet" onClick={() => setEditGroup(group.id)} aria-label={`Editar grupo ${group.name}`}>Editar</button></td></tr>)}</tbody>
        </table></div>
      </section>
      <section className="card"><h2>Documentos registrados</h2>
        {documents.filter(document => document.kind !== 'Guía docente').length ? <ul>{documents.filter(document => document.kind !== 'Guía docente').map(document =>
          <li key={document.id}><strong>{document.kind}</strong> · {document.file?.name ?? 'Fragmento de texto'}</li>)}</ul> : <p>Agrega la estructura escolar o el plan de estudios.</p>}
      </section>
    </div>
  </>;
}
