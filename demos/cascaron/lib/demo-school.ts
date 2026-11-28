'use client';

import { useSyncExternalStore } from 'react';
import type { Problem } from './sample-data';

export const demoGroup = '6A';
export const demoStudent = 'Sofía Méndez';
export const assessmentPeriods = ['Diagnóstico inicial', ...Array.from({ length: 5 }, (_, index) => `Bimestre ${index + 1}`), 'Examen final'];

export type DocumentInfo = { name: string; size: number; type: string };
export type SchoolDocument = { id: string; kind: 'Estructura escolar' | 'Plan de estudios SEP' | 'Guía docente'; file?: DocumentInfo; excerpt: string };
export type DemoGroup = { id: string; name: string; subject: Problem['subjects'][number]; teacher: string; students: string[] };
export type Challenge = Problem & { origin: 'Docente' | 'Borrador IA' | 'Referencia SEP'; reference: string; criteria: string; guide: string };
export type Assignment = { id: string; group: string; challenge: Problem; reference?: string; guidance?: string; criteria?: string; guide?: string; kind: 'Clase' | 'Casa' | 'Evaluación'; period?: string; instructions: string; students: string[] };
export type Submission = { activityId: string; title: string; subjects: Problem['subjects']; period?: string; evidence: DocumentInfo[]; reasoning: string; solution: string; score?: number; feedback?: string };
type DemoSchool = { groups: DemoGroup[]; documents: SchoolDocument[]; challenges: Challenge[]; assignments: Assignment[]; submissions: Submission[] };

const initial: DemoSchool = { groups: [], documents: [], challenges: [], assignments: [], submissions: [] };
const key = 'aula-retos-escuela-v1';
let snapshot = initial;
let lastValue: string | null | undefined;
const changes = new EventTarget();

function read(): DemoSchool {
  try {
    const value = window.localStorage.getItem(key);
    if (value !== lastValue) {
      snapshot = value ? JSON.parse(value) as DemoSchool : initial;
      lastValue = value;
    }
  } catch { /* Keep the in-memory demo available. */ }
  return snapshot;
}

function subscribe(callback: () => void) {
  const storage = (event: StorageEvent) => {
    if (event.key === key || event.key === null) callback();
  };
  changes.addEventListener('change', callback);
  window.addEventListener('storage', storage);
  return () => {
    changes.removeEventListener('change', callback);
    window.removeEventListener('storage', storage);
  };
}

export function useDemoSchool() {
  return useSyncExternalStore(subscribe, read, () => initial);
}

export function updateDemoSchool(update: (previous: DemoSchool) => DemoSchool) {
  snapshot = update(read());
  try {
    const value = JSON.stringify(snapshot);
    window.localStorage.setItem(key, value);
    lastValue = value;
  } catch { /* Continue with the state from this tab. */ }
  changes.dispatchEvent(new Event('change'));
}

export function fileInfo(file: File): DocumentInfo {
  return { name: file.name, size: file.size, type: file.type };
}

export function optionalFile(data: FormData, key: string) {
  const file = data.get(key);
  return file instanceof File && file.size > 0 ? fileInfo(file) : undefined;
}

export function saveSubmission(submission: Submission) {
  updateDemoSchool(previous => ({
    ...previous,
    submissions: [...previous.submissions.filter(item => item.activityId !== submission.activityId), submission],
  }));
}
