'use client';

import Link from 'next/link';
import type { ReactNode } from 'react';
import { AuthForms, ChangePasswordForm } from '@/components/auth-forms';
import { useAuth } from '@/components/auth-provider';
import { homeForRole, type UserRole } from '@/lib/api';

export const ROLE_LABELS: Record<UserRole, string> = {
  admin: 'Administración',
  director: 'Dirección',
  docente: 'Docente',
  alumno: 'Alumno',
};

const PORTALS: Record<Exclude<UserRole, 'admin'>, { title: string; href: string }> = {
  director: { title: 'Portal de Dirección', href: '/director' },
  docente: { title: 'Portal docente', href: '/docente' },
  alumno: { title: 'Portal del alumno', href: '/alumno' },
};

/** Renders children only for an authenticated user of ``role`` (admin may enter any portal). */
export function RoleGate({ role, children }: { role: Exclude<UserRole, 'admin'>; children: ReactNode }) {
  const { user, loading, logout } = useAuth();
  const portal = PORTALS[role];

  if (loading) return <p className="card" role="status">Cargando sesión…</p>;

  if (!user) return <AuthForms next={portal.href} aside={<div className="hero">
    <p className="eyebrow">Aula de Retos</p>
    <h1>{portal.title}</h1>
    <p>Ingresa con tu usuario o correo para continuar.</p>
  </div>} />;

  if (user.must_change_password) return <section className="card auth-narrow">
    <ChangePasswordForm required onDone={() => undefined} />
  </section>;

  if (user.rol !== role && user.rol !== 'admin') return <section className="card auth-narrow">
    <h2>Este portal es para {ROLE_LABELS[role].toLowerCase()}</h2>
    <p>Tu cuenta ({user.username}) es de {ROLE_LABELS[user.rol].toLowerCase()}.</p>
    <div className="tool-row">
      <Link className="action" href={homeForRole(user.rol)}>Ir a mi portal</Link>
      <button type="button" className="quiet" onClick={logout}>Cambiar de cuenta</button>
    </div>
  </section>;

  return <>{children}</>;
}
