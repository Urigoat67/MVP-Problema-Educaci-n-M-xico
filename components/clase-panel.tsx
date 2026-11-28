'use client';

import { useState } from 'react';
import { api } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import type { Group, Lesson } from '@/lib/types';
import { LoadState } from './catalogo';
import { ClassReels } from './reels-clase';
import { IllustrativeVideo } from './video-ilustrativo';

/** A class (group) with its illustrative video and lessons. Teachers also manage lessons here. */
export function ClassPanel({ group, manage = false }: { group: Group; manage?: boolean }) {
  const lessons = useApi<Lesson[]>(`/lessons?group_id=${group.id}`);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  return <div className="stack">
    <div><p className="eyebrow">{group.schedule ?? 'Sin horario'} · {group.nombre}</p>
      <h2>{group.subject ?? 'Clase'}</h2></div>
    <IllustrativeVideo type="group" id={group.id} />
    <section className="card">
      <h2>Lecciones</h2>
      <LoadState loading={lessons.loading} error={lessons.error} onRetry={lessons.reload} />
      {lessons.data?.length === 0 && <p>{manage ? 'Crea la primera lección de esta clase.' : 'Tu docente aún no publica lecciones.'}</p>}
      <div className="stack section">{lessons.data?.map(lesson => <details className="lesson" key={lesson.id}>
        <summary><strong>{lesson.title}</strong> <span className="eyebrow">{lesson.topic}</span></summary>
        {lesson.summary && <p className="section">{lesson.summary}</p>}
        <IllustrativeVideo type="lesson" id={lesson.id} compact />
        {manage && <button className="quiet section" onClick={async () => {
          if (!window.confirm(`¿Quitar la lección «${lesson.title}»?`)) return;
          try { await api(`/lessons/${lesson.id}`, { method: 'DELETE' }); lessons.reload(); }
          catch (e) { setError(e instanceof Error ? e.message : 'No se pudo quitar la lección.'); }
        }}>Quitar lección</button>}
      </details>)}</div>
      {manage && <form className="form section" onSubmit={async event => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        setSaving(true);
        setError('');
        try {
          await api('/lessons', { json: {
            group_id: group.id, title: String(data.get('title')).trim(), topic: String(data.get('topic')).trim(),
            summary: String(data.get('summary')).trim() || null,
          } });
          form.reset();
          lessons.reload();
        } catch (e) {
          setError(e instanceof Error ? e.message : 'No se pudo crear la lección.');
        } finally {
          setSaving(false);
        }
      }}>
        <h3>Nueva lección</h3>
        <label>Título<input name="title" required maxLength={120} placeholder="Fracciones equivalentes" /></label>
        <label>Tema del video<input name="topic" required minLength={3} maxLength={200} placeholder="Qué son las fracciones equivalentes y cómo encontrarlas" /></label>
        <label>Resumen para el alumno <span className="eyebrow">Opcional</span><textarea name="summary" rows={2} maxLength={2000} /></label>
        <button className="action" disabled={saving}>{saving ? 'Guardando…' : 'Crear lección'}</button>
      </form>}
      {error && <p role="alert">{error}</p>}
    </section>
    {manage && <ClassReels groupId={group.id} />}
  </div>;
}
