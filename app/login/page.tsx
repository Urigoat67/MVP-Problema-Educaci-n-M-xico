import type { Metadata } from 'next';
import { Suspense } from 'react';
import { Shell } from '@/components/shell';
import { LoginFromQuery } from './login-from-query';

export const metadata: Metadata = { title: 'Acceso' };

export default function LoginPage() {
  return <Shell><Suspense><LoginFromQuery /></Suspense></Shell>;
}
