import type { Metadata } from 'next';
import { RoleGate } from '@/components/role-gate';
import { Shell } from '@/components/shell';
import { Student } from '@/components/alumno';

export const metadata: Metadata = { title: 'Alumno' };

export default function Page() {
  return <Shell role="Alumno"><RoleGate role="alumno"><Student /></RoleGate></Shell>;
}
