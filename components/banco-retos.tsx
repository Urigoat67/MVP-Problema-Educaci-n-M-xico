'use client';

import { useState, type FormEvent } from 'react';
import { api } from '@/lib/api';
import type { Challenge, ChallengeInput } from '@/lib/types';
import { useCatalog } from './catalogo';

/** Teacher/director adds a challenge to their school's bank (POST /challenges). */
export function ChallengeForm({ onCreated }: { onCreated(challenge: Challenge): void }) {
  const catalog = useCatalog();
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; text: string }>();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const subjects = data.getAll('subjects').map(String);
    if (!subjects.length) return setStatus({ ok: false, text: 'Elige al menos una materia.' });
    const payload: ChallengeInput = {
      title: String(data.get('title')).trim(),
      subjects,
      prompt: String(data.get('prompt')).trim(),
      reading: String(data.get('reading')).trim() || null,
    };
    setSaving(true);
    setStatus(undefined);
    try {
      const created = await api<Challenge>('/challenges', { json: payload });
      form.reset();
      setStatus({ ok: true, text: `«${created.title}» quedó en el banco de tu escuela.` });
      onCreated(created);
    } catch (e) {
      setStatus({ ok: false, text: e instanceof Error ? e.message : 'No se pudo guardar el reto.' });
    } finally {
      setSaving(false);
    }
  }

  return <details className="card challenge-author">
    <summary><strong>Crear un reto para mi escuela</strong></summary>
    <form className="form section" onSubmit={submit}>
      <label>Título<input name="title" required minLength={3} maxLength={120} placeholder="Ahorro para el paseo escolar" /></label>
      <fieldset className="team-assignment">
        <legend>Materias</legend>
        <div className="tool-row">{(catalog?.subjects ?? []).map((subject, index) => <label className="choice" key={subject}>
          <input name="subjects" type="checkbox" value={subject} defaultChecked={index === 0} /> {subject}
        </label>)}</div>
      </fieldset>
      <label>Lectura o contexto <span className="eyebrow">Opcional</span>
        <textarea name="reading" rows={3} maxLength={4000} placeholder="Situación, datos o texto que el alumno leerá antes de la consigna" /></label>
      <label>Consigna<textarea name="prompt" rows={4} required minLength={10} maxLength={2600}
        placeholder="Qué debe resolver el alumno y qué debe justificar" /></label>
      <p className="hint">Solo lo verán los docentes y alumnos de tu escuela.</p>
      <button className="action" disabled={saving || !catalog}>{saving ? 'Guardando…' : 'Guardar en el banco'}</button>
      {status && <p className={status.ok ? 'callout' : 'form-error'} role={status.ok ? 'status' : 'alert'}>{status.text}</p>}
    </form>
  </details>;
}
