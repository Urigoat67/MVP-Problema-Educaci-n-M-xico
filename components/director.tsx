'use client';

import { useState } from 'react';
import { SchoolManagement } from './gestion-escolar';
import { SchoolBoard } from './tableros';

export function Director() {
  const [view, setView] = useState<'board' | 'management'>('board');
  return <>
    <div className="tabs" role="group" aria-label="Vistas de dirección">
      <button aria-pressed={view === 'board'} onClick={() => setView('board')}>Tablero escolar</button>
      <button aria-pressed={view === 'management'} onClick={() => setView('management')}>Gestión escolar</button>
    </div>
    {view === 'board' ? <SchoolBoard source="school" /> : <SchoolManagement />}
  </>;
}
