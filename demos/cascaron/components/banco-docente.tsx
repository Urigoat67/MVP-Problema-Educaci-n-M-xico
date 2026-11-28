'use client';

import { useState } from 'react';
import { optionalFile, updateDemoSchool, useDemoSchool, type Challenge } from '@/lib/demo-school';
import { subjects } from '@/lib/sample-data';

export function ChallengeAuthor({ group, onSave }: { group: string; onSave: (id: string) => void }) {
  const { documents } = useDemoSchool();
  const [source, setSource] = useState<Challenge['origin']>('Docente');
  const [guideId, setGuideId] = useState('');
  const [prompt, setPrompt] = useState('');
  const [status, setStatus] = useState('');
  const guides = documents.filter(item => item.kind === 'Guía docente' || item.kind === 'Plan de estudios SEP');
  const guide = guides.find(item => item.id === guideId);

  return <>
  <div className="grid two section">
    <form className="card form" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const title = String(data.get('title')).trim();
      const selectedSubjects = subjects.filter(subject => data.getAll('subjects').includes(subject));
      if (!selectedSubjects.length) { setStatus('Elige al menos una materia.'); return; }
      if (!title || !prompt.trim()) { setStatus('Escribe el título y la consigna del reto.'); return; }
      const challenge: Challenge = { id:crypto.randomUUID(), title, prompt:prompt.trim(), origin:source,
        subjects:selectedSubjects, reference:String(data.get('reference')).trim(),
        criteria:String(data.get('criteria')).trim(), guide:guide?.excerpt ?? '' };
      updateDemoSchool(previous => ({ ...previous, challenges:[...previous.challenges, challenge] }));
      setStatus('Reto guardado en el banco.');
      onSave(challenge.id);
    }}>
      <h2>Crear reto</h2>
      <label>Origen<select value={source} onChange={event => setSource(event.target.value as Challenge['origin'])}>
        <option>Docente</option><option>Borrador IA</option><option>Referencia SEP</option></select></label>
      <label>Documento guía<select value={guideId} onChange={event => setGuideId(event.target.value)}>
        <option value="">Sin documento guía</option>{guides.map(item => <option key={item.id} value={item.id}>{item.kind} · {item.file?.name ?? item.excerpt.slice(0, 45)}</option>)}
      </select></label>
      <label>Título<input name="title" maxLength={120} required /></label>
      <fieldset className="team-assignment">
        <legend>Materias</legend>
        <div className="tool-row">{subjects.map((subject, index) => <label className="choice" key={subject}>
          <input name="subjects" type="checkbox" value={subject} defaultChecked={index === 0} /> {subject}
        </label>)}</div>
      </fieldset>
      {source === 'Borrador IA' && <>
        <button className="quiet" type="button" disabled={Boolean(prompt.trim())} onClick={() => {
          setPrompt([`Para el grupo ${group}, elige una situación de tu escuela relacionada con el siguiente objetivo.`,
            guide?.excerpt ? `Objetivo de la guía: ${guide.excerpt}` : 'Objetivo: usar información del entorno para justificar una decisión.',
            'Anota dos datos, explica cómo los usarías y escribe una conclusión que se pueda comprobar.'].join('\n\n'));
        }}>Cargar borrador de ejemplo</button>
        <p>El borrador de demo usa una plantilla editable. Elige una meta y ajusta la consigna al grado.</p>
      </>}
      {source === 'Referencia SEP' && <p>Usa un fragmento del plan como referencia para escribir la consigna.</p>}
      <label>Consigna<textarea value={prompt} onChange={event => setPrompt(event.target.value)} rows={5} maxLength={2600} required /></label>
      <label>Solución esperada o ejemplo de respuesta<textarea name="reference" rows={2} maxLength={1200} /></label>
      <label>Criterios adicionales de evaluación<textarea name="criteria" rows={2} maxLength={600} placeholder="Un criterio por línea" /></label>
      <button className="action">Guardar en el banco y preparar actividad</button>
    </form>
    <form className="card form" onSubmit={event => {
      event.preventDefault();
      const form = event.currentTarget;
      const data = new FormData(form);
      const file = optionalFile(data, 'file');
      const excerpt = String(data.get('excerpt')).trim();
      if (!file && !excerpt) { setStatus('Selecciona una guía o pega un ejemplo.'); return; }
      const id = crypto.randomUUID();
      updateDemoSchool(previous => ({ ...previous, documents:[...previous.documents, {id, kind:'Guía docente', file, excerpt }] }));
      setGuideId(id);
      form.reset();
      setStatus('Guía docente registrada.');
    }}>
      <h2>Guías y ejemplos</h2>
      <label>Archivo de guía<input name="file" type="file" accept=".pdf,.docx,.txt" /></label>
      <label>Ejemplo, meta o fragmento de la guía<textarea name="excerpt" rows={4} maxLength={1600} /></label>
      <p>Pega el texto que quieres reutilizar al redactar o evaluar un reto.</p>
      <button className="action">Registrar guía</button>
    </form>
  </div>
  {status && <p className="callout section" role="status">{status}</p>}
  </>;
}
