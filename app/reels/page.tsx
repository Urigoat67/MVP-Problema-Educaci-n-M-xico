'use client';

import { useState } from 'react';
import { Shell } from '@/components/shell';
import { API_BASE_URL as API, API_PREFIX, apiFetch, getStoredToken } from '@/lib/api';

type Reel = {
  id: number;
  tema: string;
  titulo: string;
  status: string;
  duracion: number | null;
  error: string | null;
  media_asset_id?: string | null;
};

export default function ReelsPage() {
  const [tema, setTema] = useState('');
  const [nivel, setNivel] = useState('primaria');
  const [reel, setReel] = useState<Reel | null>(null);
  const [cargando, setCargando] = useState(false);
  const [videoSrc, setVideoSrc] = useState('');

  async function crear(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!tema.trim()) return;
    setCargando(true);
    setReel(null);
    setVideoSrc('');
    try {
      // With a session the token goes along: the reel is the student's and his teacher sees it.
      const nuevo = await apiFetch<Reel>(`${API_PREFIX}/reels`, {
        method: 'POST',
        body: JSON.stringify({ tema: tema.trim(), nivel }),
      });
      setReel(nuevo);
      await esperar(nuevo.id);
    } catch (e) {
      setReel({ id: 0, tema, titulo: '', status: 'error', duracion: null, error: e instanceof Error ? e.message : 'Error inesperado.' });
    } finally {
      setCargando(false);
    }
  }

  async function esperar(id: number) {
    for (let i = 0; i < 45; i++) {
      await new Promise((r) => setTimeout(r, 2000));
      const data = await apiFetch<Reel>(`${API_PREFIX}/reels/${id}`);
      setReel(data);
      if (data.status === 'ready') {
        setVideoSrc(await playableUrl(data));
        return;
      }
      if (data.status === 'error') return;
    }
  }

  /** <video> can't send the token: logged-in users get a signed URL, anonymous ones the open route. */
  async function playableUrl(data: Reel): Promise<string> {
    if (getStoredToken() && data.media_asset_id) {
      const { url } = await apiFetch<{ url: string }>(`${API_PREFIX}/media/${data.media_asset_id}/url`);
      return `${API}${url}`;
    }
    return `${API}${API_PREFIX}/reels/${data.id}/video`;
  }

  const listo = reel?.status === 'ready' && Boolean(videoSrc);

  return (
    <Shell>
      <section className="hero">
        <p className="eyebrow">Ghopper · Reels de aprendizaje</p>
        <h1>Aprende en 15 segundos</h1>
        <p>Escribe un tema y Ghopper te genera un video corto animado para entenderlo.</p>
      </section>

      <form className="card form section" onSubmit={crear}>
        <label>
          Tema
          <input
            value={tema}
            onChange={(e) => setTema(e.target.value)}
            placeholder="Ej. ¿Por qué flotan los barcos?"
            required
          />
        </label>
        <label>
          Nivel
          <select value={nivel} onChange={(e) => setNivel(e.target.value)}>
            <option value="primaria">Primaria</option>
            <option value="secundaria">Secundaria</option>
          </select>
        </label>
        <button className="action" type="submit" disabled={cargando}>
          {cargando ? 'Generando…' : 'Crear video'}
        </button>
      </form>

      {reel && (
        <section className="section">
          <div className="card">
            {reel.status === 'processing' || reel.status === 'pending' ? (
              <p role="status">Ghopper está animando tu video…</p>
            ) : reel.status === 'error' ? (
              <p role="alert">No se pudo generar: {reel.error}</p>
            ) : null}
            {listo && (
              <video
                controls
                autoPlay
                playsInline
                src={videoSrc}
                style={{ width: '100%', maxWidth: 420, borderRadius: '1rem', display: 'block', margin: '0 auto' }}
              />
            )}
          </div>
        </section>
      )}
    </Shell>
  );
}
