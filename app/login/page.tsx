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
  const tab = TABS.find(item => item === query.tab) ?? 'login';
  const next = typeof query.next === 'string' ? query.next : undefined;
  return <Shell><AuthForms key={tab} initialTab={tab} next={next} /></Shell>;
}
