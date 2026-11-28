import type { Metadata } from 'next';
import { AuthForms, type AuthTab } from '@/components/auth-forms';
import { Shell } from '@/components/shell';

export const metadata: Metadata = { title: 'Acceso' };

const TABS: AuthTab[] = ['login', 'register', 'school'];

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  // ?tab=personal -> "Crear cuenta" with the "Sin escuela" section open.
  const personal = query.tab === 'personal';
  const tab = personal ? 'register' : TABS.find(item => item === query.tab) ?? 'login';
  const next = typeof query.next === 'string' ? query.next : undefined;
  return <Shell>
    <AuthForms key={String(query.tab)} initialTab={tab} registerMode={personal ? 'personal' : 'school'} next={next} />
  </Shell>;
}
