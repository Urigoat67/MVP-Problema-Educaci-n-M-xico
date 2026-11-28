'use client';

import { useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { Challenge, Evaluation, Proposal } from '@/lib/types';
import { emptyProposal, useCatalog } from './catalogo';
import { EvaluationConversation, evaluationPhases } from './evaluacion-propuesta';
import { IllustrativeVideo } from './video-ilustrativo';
import { PromptPreview } from './vista-previa-prompt';

/** A bank challenge solved by the student. The backend evaluates it and stores the result. */
export function StudentChallenge({ challenge, firstName, onEvaluated }: {
  challenge: Challenge;
  firstName: string;
  onEvaluated: () => void;
}) {
  const catalog = useCatalog();
  const [proposal, setProposal] = useState<Proposal>(() => (catalog ? emptyProposal(catalog) : {}));
  const [question, setQuestion] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [withTutor, setWithTutor] = useState(false);
  const [startedAt, setStartedAt] = useState<number>();
  const [result, setResult] = useState<Evaluation>();
  const [error, setError] = useState('');
  const [sent, setSent] = useState<{ proposal: Proposal; question: string }>();
  const pending = useRef(false);
  const hasResponse = Object.values(proposal).some(value => value.trim());
  const example = challenge.examples[0];

  if (!catalog) return <p role="status">Cargando…</p>;

  function reset(next: Partial<{ proposal: Proposal; question: string }> = {}) {
    if (next.proposal) setProposal(next.proposal);
    if (next.question !== undefined) setQuestion(next.question);
    setConfirmed(false);
    setResult(undefined);
    setSent(undefined);
    setError('');
  }

  async function evaluate() {
    if (pending.current || !confirmed || !hasResponse) return;
    pending.current = true;
    const start = Date.now();
    setStartedAt(start);
    setSent({ proposal, question });
    setResult(undefined);
    setError('');
    try {
      const evaluation = await api<Evaluation>('/evaluations', {
        json: { challenge_id: challenge.id, proposal, question },
      });
      const finishAfter = start + evaluationPhases[evaluationPhases.length - 1].at + 900;
      await new Promise(resolve => setTimeout(resolve, Math.max(0, finishAfter - Date.now())));
      setResult(evaluation);
      onEvaluated();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Vuelve a intentar.');
    } finally {
      pending.current = false;
      setStartedAt(undefined);
    }
  }

  return <>
    <section className="card section exercise">
      <p className="eyebrow">{challenge.subjects.join(' + ')}</p>
      <h1>{challenge.title}</h1>
      {challenge.reading && <><h2 className="section">Lee la historia</h2><p>{challenge.reading}</p></>}
      <h2 className="section">El reto</h2><p>{challenge.prompt}</p>
      <div className="tabs" role="group" aria-label="Modo de práctica">
        <button aria-pressed={!withTutor} onClick={() => setWithTutor(false)}>Practicar por mi cuenta</button>
        <button aria-pressed={withTutor} onClick={() => setWithTutor(true)}>Practicar con mi tutor</button>
      </div>
      {withTutor && <aside className="callout">Lean la consigna juntos. Pregunta «¿Qué datos tienes?» y deja que {firstName} explique su idea con sus palabras.</aside>}
    </section>
    <IllustrativeVideo type="challenge" id={challenge.id} />
    <div className="proposal-layout section">
      <form className="card form" onSubmit={event => { event.preventDefault(); void evaluate(); }}>
        <div className="row"><h2>Tu propuesta</h2>
          {example && <button className="quiet" type="button" disabled={Boolean(startedAt)} onClick={() => {
            if ((hasResponse || question.trim()) && !window.confirm('¿Reemplazar lo que escribiste con los datos de la demo?')) return;
            reset({ proposal: { ...emptyProposal(catalog), ...example.proposal }, question: example.question });
          }}>Ingresar datos para demo</button>}
        </div>
        {catalog.criteria.map(field => <label key={field.key}>{field.field}
          <textarea rows={3} maxLength={1500} value={proposal[field.key] ?? ''} placeholder={field.help} readOnly={Boolean(startedAt)}
            onChange={event => reset({ proposal: { ...proposal, [field.key]: event.target.value } })} />
        </label>)}
        <label>¿Qué quieres preguntarle a la IA? <span className="eyebrow">Opcional</span>
          <textarea rows={2} maxLength={600} value={question} readOnly={Boolean(startedAt)}
            placeholder="Por ejemplo: ¿qué paso me falta explicar?"
            onChange={event => reset({ question: event.target.value })} />
        </label>
        {!confirmed && <button className="quiet" type="button" disabled={!hasResponse} onClick={() => setConfirmed(true)}>Confirmar datos cargados</button>}
        <button className="action" disabled={Boolean(startedAt) || !confirmed}>Evaluar respuesta</button>
      </form>
      <section className="card" aria-label="Revisión de la respuesta">
        <h2>Asistente de aprendizaje</h2>
        {sent && <EvaluationConversation proposal={sent.proposal} question={sent.question}
          startedAt={startedAt} evaluation={result} individual />}
        {result?.result_id && <p className="callout section" role="status">Guardamos este resultado en tu avance.</p>}
        {error && <p className="callout section" role="alert">{error}</p>}
        {confirmed && !sent && <PromptPreview challengeId={challenge.id} proposal={proposal} guidance={question} />}
        {!confirmed && <p>Confirma tus datos para ver cómo se arma el prompt con tu propuesta.</p>}
      </section>
    </div>
  </>;
}
