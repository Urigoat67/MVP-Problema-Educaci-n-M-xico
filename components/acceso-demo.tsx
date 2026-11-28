'use client';

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, ApiError, guardarToken, leerToken } from '@/lib/api';
import type { Rol, Usuario } from '@/lib/tipos';

type Portal = 'Docente' | 'Alumno' | 'Dirección';

const rolesPorPortal: Record<Portal, Rol[]> = {
  Docente: ['docente'],
  Alumno: ['alumno'],
  Dirección: ['director', 'admin'],
};

const titulos: Record<Portal, string> = {
  Docente: 'Portal docente',
  Alumno: 'Portal del alumno',
  Dirección: 'Portal de Dirección',
};

const Sesion = createContext<Usuario | null>(null);

export function useUsuario() {
  const usuario = useContext(Sesion);
  if (!usuario) throw new Error('useUsuario debe usarse dentro de DemoAccess.');
  return usuario;
}

/** Inicio de sesión real contra el backend (`/auth/login` + `/auth/me`). */
export function DemoAccess({ role, children }: { role: Portal; children: ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null);
  const [revisando, setRevisando] = useState(true);
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);
  const permitidos = rolesPorPortal[role];

  async function cargarUsuario() {
    const yo = await api<Usuario>('/auth/me');
    if (!permitidos.includes(yo.rol)) throw new ApiError(`Esta cuenta no tiene acceso al ${titulos[role].toLowerCase()}.`, 403);
    setUsuario(yo);
  }

  useEffect(() => {
    if (!leerToken()) { setRevisando(false); return; }
    cargarUsuario().catch(() => undefined).finally(() => setRevisando(false));
    // Solo al montar: restaura la sesión guardada.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function salir() {
    guardarToken(null);
    setUsuario(null);
    setError('');
  }

  if (revisando) return <p role="status">Cargando…</p>;

  if (usuario) return <Sesion.Provider value={usuario}>
    <div className="demo-session">
      <span>{usuario.nombre_completo}{usuario.plantel_nombre && ` · ${usuario.plantel_nombre}`}</span>
      <button type="button" className="quiet" onClick={salir}>Cerrar sesión</button>
    </div>
    {children}
  </Sesion.Provider>;

  return <section className="demo-login" aria-labelledby="demo-login-title">
    <div className="hero">
      <p className="eyebrow">Aula de Retos</p>
      <h1 id="demo-login-title">{titulos[role]}</h1>
      <p>Ingresa con tu usuario y contraseña.</p>
    </div>
    <form className="card form" onSubmit={async event => {
      event.preventDefault();
      const valores = new FormData(event.currentTarget);
      setEnviando(true);
      setError('');
      try {
        const { access_token } = await api<{ access_token: string }>('/auth/login', {
          form: { username: String(valores.get('username')), password: String(valores.get('password')) },
        });
        guardarToken(access_token);
        await cargarUsuario();
      } catch (e) {
        guardarToken(null);
        setError(e instanceof Error ? e.message : 'No se pudo iniciar sesión.');
      } finally {
        setEnviando(false);
      }
    }}>
      <h2>Iniciar sesión</h2>
      <label>Usuario<input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} required /></label>
      <label>Contraseña<input name="password" type="password" autoComplete="current-password" required /></label>
      {error && <p role="alert">{error}</p>}
      <button className="action" disabled={enviando}>{enviando ? 'Entrando…' : 'Iniciar sesión'}</button>
    </form>
  </section>;
}
