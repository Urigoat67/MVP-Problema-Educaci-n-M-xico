import type { Metadata } from 'next';
import { RoleGate } from '@/components/role-gate';
import { Shell } from '@/components/shell';
import { Director } from '@/components/director';

export const metadata: Metadata = { title: 'Dirección' };

export default function Page() {
  return <Shell role="Dirección"><RoleGate role="director"><Director /></RoleGate></Shell>;
}
