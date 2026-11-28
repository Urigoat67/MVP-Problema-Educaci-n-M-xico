'use client';

import { API_BASE_URL } from '@/lib/api';
import { useApi } from '@/lib/use-api';
import type { ClassReel } from '@/lib/types';
import { LoadState } from './catalogo';

const STATUS_TEXT: Record<string, string> = {
  pending: 'En cola', processing: 'Generándose', stale: 'Se quedó atorado', error: 'Falló', expired: 'Archivo no disponible',
};

/** Every reel already generated in a class: class video, lesson videos and students' reels. */
export function ClassReels({ groupId }: { groupId: number }) {
  const reels = useApi<ClassReel[]>(`/reels/class/${groupId}`);
  const ready = reels.data?.filter(reel => reel.video_url) ?? [];
  const others = reels.data?.filter(reel => !reel.video_url) ?? [];

  return <section className="card">
    <div className="row"><h2>Reels de la clase</h2>
      <button className="quiet" onClick={reels.reload}>Actualizar</button></div>
    <p>Videos ya generados en esta clase: el de la clase, los de cada lección y los que crearon tus alumnos.</p>
    <LoadState loading={reels.loading} error={reels.error} onRetry={reels.reload} />
    {reels.data?.length === 0 && <p className="section">Todavía no se ha generado ningún reel en esta clase.</p>}
    {ready.length > 0 && <div className="reel-grid section">{ready.map(reel => <article className="reel-card" key={reel.reel_id}>
      <video className="video-player" controls preload="metadata" playsInline src={`${API_BASE_URL}${reel.video_url}`}>
        Tu navegador no puede reproducir este video.
      </video>
      <p className="eyebrow">{reel.source_label}{reel.author_name ? ` · ${reel.author_name}` : ''}</p>
      <h3>{reel.title}</h3>
      <p className="hint">{new Date(reel.created_at).toLocaleDateString('es-MX', { day: 'numeric', month: 'short' })}
        {reel.duration ? ` · ${Math.round(reel.duration)} s` : ''}</p>
    </article>)}</div>}
    {others.length > 0 && <ul className="section">{others.map(reel => <li key={reel.reel_id}>
      <strong>{reel.title}</strong> · {reel.source_label}{reel.author_name ? ` (${reel.author_name})` : ''} · {STATUS_TEXT[reel.status] ?? reel.status}
    </li>)}</ul>}
  </section>;
}
