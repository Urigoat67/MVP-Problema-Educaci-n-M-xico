'use client';

import { useState, type FormEvent } from 'react';
import { API_PREFIX, apiDownload } from '@/lib/api';

type Role = 'alumno' | 'docente';

const COPY: Record<Role, { title: string; who: string; hint: string }> = {
  alumno: {
    title: 'Subir alumnos',
    who: 'alumnos',
    hint: 'Una fila por alumno. En «grupo» escribe su grupo (ej. 5° A): si no existe se crea y el alumno queda inscrito.',
  },
  docente: {
    title: 'Subir profesores',
    who: 'profesores',
    hint: 'Una fila por profesor. Si escribes un «grupo», queda como titular de ese grupo (si aún no tiene uno).',
  },
};

function save(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

/** Bulk registration of one role from an Excel file (POST /users/import-excel?rol=). */
export function ExcelUpload({ role, onImported }: { role: Role; onImported(): void }) {
  const copy = COPY[role];
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; text: string }>();

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setStatus(undefined);
    try {
      await action();
    } catch (e) {
      setStatus({ ok: false, text: e instanceof Error ? e.message : 'No se pudo completar la operación.' });
    } finally {
      setBusy(false);
    }
  }

  const downloadExample = () => run(async () => {
    const { blob, filename } = await apiDownload(`${API_PREFIX}/users/excel-template?rol=${role}`);
    save(blob, filename);
  });

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get('file');
    if (!(file instanceof File) || !file.size) return setStatus({ ok: false, text: 'Elige un archivo .xlsx.' });
    void run(async () => {
      const body = new FormData();
      body.append('file', file);
      const { blob, filename, headers } = await apiDownload(`${API_PREFIX}/users/import-excel?rol=${role}`, { method: 'POST', body });
      save(blob, filename);
      const created = Number(headers.get('X-Import-Created') ?? 0);
      const errors = Number(headers.get('X-Import-Errors') ?? 0);
      form.reset();
      onImported();
      setStatus({
        ok: errors === 0,
        text: `${created} ${copy.who} registrados${errors ? ` y ${errors} filas con error (revisa el motivo en el archivo descargado)` : ''}. `
          + 'Se descargó un Excel con sus usuarios y contraseñas temporales: guárdalo y repártelas.',
      });
    });
  }

  return <form className="card form" onSubmit={upload}>
    <h2>{copy.title}</h2>
    <p>{copy.hint}</p>
    <button type="button" className="quiet" disabled={busy} onClick={() => void downloadExample()}>Descargar ejemplo</button>
    <label>Archivo Excel (.xlsx)<input name="file" type="file" accept=".xlsx" required /></label>
    <button className="action" disabled={busy}>{busy ? 'Procesando…' : copy.title}</button>
    {status && <p className={status.ok ? 'callout' : 'form-error'} role={status.ok ? 'status' : 'alert'}>{status.text}</p>}
  </form>;
}

/** Roster of the school as Excel (never passwords). */
export function RosterDownload() {
  const [error, setError] = useState('');
  return <p className="section">
    <button type="button" className="quiet" onClick={async () => {
      try {
        const { blob, filename } = await apiDownload(`${API_PREFIX}/users/export-excel`);
        save(blob, filename);
        setError('');
      } catch (e) {
        setError(e instanceof Error ? e.message : 'No se pudo descargar el padrón.');
      }
    }}>Descargar padrón de la escuela</button>
    {error && <span role="alert"> {error}</span>}
  </p>;
}
