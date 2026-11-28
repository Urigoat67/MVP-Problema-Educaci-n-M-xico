'use client';

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, ApiError, readToken, storeToken } from '@/lib/api';
import type { Role, User } from '@/lib/types';

type Portal = 'Docente' | 'Alumno' | 'Dirección';

const portalRoles: Record<Portal, Role[]> = {
  Docente: ['docente'],
  Alumno: ['alumno'],
  Dirección: ['director', 'admin'],
};

const titles: Record<Portal, string> = {
  Docente: 'Portal docente',
  Alumno: 'Portal del alumno',
  Dirección: 'Portal de Dirección',
};

const SessionContext = createContext<User | null>(null);

export function useUser() {
  const user = useContext(SessionContext);
  if (!user) throw new Error('useUser must be used inside DemoAccess.');
  return user;
}

/** Real sign-in against the backend (`/auth/login` + `/auth/me`). */
export function DemoAccess({ role, children }: { role: Portal; children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const allowed = portalRoles[role];

  async function loadUser() {
    const me = await api<User>('/auth/me');
    if (!allowed.includes(me.rol)) throw new ApiError(`Esta cuenta no tiene acceso al ${titles[role].toLowerCase()}.`, 403);
    setUser(me);
  }

  useEffect(() => {
    if (!readToken()) { setChecking(false); return; }
    loadUser().catch(() => undefined).finally(() => setChecking(false));
    // Mount only: restore the stored session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function signOut() {
    storeToken(null);
    setUser(null);
    setError('');
  }

  if (checking) return <p role="status">Cargando…</p>;

  if (user) return <SessionContext.Provider value={user}>
    <div className="demo-session">
      <span>{user.nombre_completo}{user.school_name && ` · ${user.school_name}`}</span>
      <button type="button" className="quiet" onClick={signOut}>Cerrar sesión</button>
    </div>
    {children}
  </SessionContext.Provider>;

  return <section className="demo-login" aria-labelledby="demo-login-title">
    <div className="hero">
      <p className="eyebrow">Aula de Retos</p>
      <h1 id="demo-login-title">{titles[role]}</h1>
      <p>Ingresa con tu usuario o correo y tu contraseña.</p>
    </div>
    <form className="card form" onSubmit={async event => {
      event.preventDefault();
      const values = new FormData(event.currentTarget);
      setSending(true);
      setError('');
      try {
        const { access_token } = await api<{ access_token: string }>('/auth/login', {
          form: { username: String(values.get('username')), password: String(values.get('password')) },
        });
        storeToken(access_token);
        await loadUser();
      } catch (e) {
        storeToken(null);
        setError(e instanceof Error ? e.message : 'No se pudo iniciar sesión.');
      } finally {
        setSending(false);
      }
    }}>
      <h2>Iniciar sesión</h2>
      <label>Usuario o correo<input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} required /></label>
      <label>Contraseña<input name="password" type="password" autoComplete="current-password" required /></label>
      {error && <p role="alert">{error}</p>}
      <button className="action" disabled={sending}>{sending ? 'Entrando…' : 'Iniciar sesión'}</button>
    </form>
  </section>;
}
