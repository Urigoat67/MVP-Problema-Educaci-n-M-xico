import type { Metadata } from 'next';
import { RoleGate } from '@/components/role-gate';
import { Shell } from '@/components/shell';
import { Teacher } from '@/components/docente';

export const metadata: Metadata = { title: 'Docente' };

export default function Page() {
  return <Shell role="Docente"><RoleGate role="docente"><Teacher /></RoleGate></Shell>;
}
