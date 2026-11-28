'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/components/auth-provider';
import { ROLE_LABELS } from '@/components/role-gate';
import { isIndependent } from '@/lib/api';

export function SessionMenu() {
  const { user, loading, logout } = useAuth();
  const router = useRouter();

  if (loading) return null;
  if (!user) return <Link className="quiet" href="/login">Iniciar sesión</Link>;

  return <div className="session-menu">
    <span><strong>{user.nombre_completo}</strong> · {ROLE_LABELS[user.rol]}{isIndependent(user) && ' · Cuenta personal'}</span>
    <button type="button" className="quiet" onClick={() => {logout(); router.push('/');}}>Cerrar sesión</button>
  </div>;
}
