'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { PromptSection, Proposal } from '@/lib/types';

/** Shows the exact prompt the backend will send to the AI (`POST /evaluations/prompt`). */
export function PromptPreview({ challengeId, proposal, guidance }: {
  challengeId: number;
  proposal: Proposal;
  guidance: string;
}) {
  const [sections, setSections] = useState<PromptSection[]>();
  const [error, setError] = useState('');
  const payload = JSON.stringify({ challenge_id: challengeId, proposal, question: guidance });

  useEffect(() => {
    let current = true;
    api<PromptSection[]>('/evaluations/prompt', { json: JSON.parse(payload) })
      .then(data => { if (current) { setSections(data); setError(''); } })
      .catch((e: Error) => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [payload]);

  return <section className="prompt-preview" aria-label="Vista previa del prompt">
    <h3>Vista previa del prompt</h3>
    <p>Un buen prompt explica el objetivo, aporta contexto, muestra tu razonamiento y pide una respuesta concreta.</p>
    {error && <p role="alert">{error}</p>}
    {sections && <div className="prompt-preview-body">
      {sections.map(({ title, text }) => <div key={title}>
        <h4>{title}</h4><p>{text}</p>
      </div>)}
    </div>}
  </section>;
}
