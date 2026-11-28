'use client';

import { useSearchParams } from 'next/navigation';
import { AuthForms, type AuthTab } from '@/components/auth-forms';

const TABS: AuthTab[] = ['login', 'register', 'school'];

/** Reads ?tab= / ?next= on the client (static export has no server-side query). */
export function LoginFromQuery() {
  const query = useSearchParams();
  const rawTab = query.get('tab');
  // ?tab=personal -> "Crear cuenta" with the "Sin escuela" section open.
  const personal = rawTab === 'personal';
  const tab = personal ? 'register' : TABS.find(item => item === rawTab) ?? 'login';
  const next = query.get('next') ?? undefined;
  return <AuthForms key={String(rawTab)} initialTab={tab} registerMode={personal ? 'personal' : 'school'} next={next} />;
}
