'use client';

import { useCallback, useEffect, useState } from 'react';
import { api, API_BASE_URL } from '@/lib/api';
import type { ContentType, ContentVideo } from '@/lib/types';

const RENDERING = new Set(['pending', 'processing']);
const POLL_MS = 4000;

/**
 * Illustrative video of a challenge, class or lesson. The backend generates it
 * once with the reel core and every student reuses the stored file.
 */
export function IllustrativeVideo({ type, id, compact = false }: { type: ContentType; id: number; compact?: boolean }) {
  const path = `/videos/${type}/${id}`;
  const [video, setVideo] = useState<ContentVideo>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setVideo(await api<ContentVideo>(path));
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo cargar el video.');
    }
  }, [path]);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    if (!video || !RENDERING.has(video.status)) return;
    const timer = window.setTimeout(() => void refresh(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [video, refresh]);

  async function request(regenerate = false) {
    setBusy(true);
    try {
      setVideo(await api<ContentVideo>(`${path}${regenerate ? '?regenerate=true' : ''}`, { method: 'POST' }));
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo pedir el video.');
    } finally {
      setBusy(false);
    }
  }

  const status = video?.status;
  return <section className={compact ? 'video-box compact' : 'card section video-box'} aria-label="Video ilustrativo">
    {!compact && <p className="eyebrow">Video ilustrativo</p>}
    {error && <p role="alert">{error}</p>}
    {!video && !error && <p role="status">Cargando…</p>}
    {status === 'ready' && video?.video_url && <>
      {video.video_title && <h3>{video.video_title}</h3>}
      <video className="video-player" controls preload="metadata" playsInline src={`${API_BASE_URL}${video.video_url}`}
        onError={() => void refresh()} /* signed URL expired: get a fresh one */ />
      {video.can_regenerate && <button className="quiet section" disabled={busy} onClick={() => {
        if (window.confirm('¿Generar una nueva versión del video para todos los alumnos?')) void request(true);
      }}>Generar una versión nueva</button>}
    </>}
    {status && RENDERING.has(status) && <p className="evaluating" role="status"><span aria-hidden="true" />
      Ghopper está creando el video (suele tardar uno o dos minutos). Quedará guardado para todo el grupo.</p>}
    {(status === 'none' || status === 'error' || status === 'stale' || status === 'expired') && <>
      <p>{status === 'none' ? 'Aún no hay video para este tema.'
        : status === 'expired' ? 'El video ya no está disponible.'
        : 'La última vez no se pudo crear el video.'} Se genera una sola vez y queda guardado para todos.</p>
      <button className="action" disabled={busy} onClick={() => void request()}>
        {busy ? 'Pidiendo…' : status === 'none' ? 'Ver video ilustrativo' : 'Intentar de nuevo'}
      </button>
    </>}
  </section>;
}
