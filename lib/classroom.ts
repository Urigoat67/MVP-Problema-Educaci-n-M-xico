// UI state types for classroom activities. Content (challenges, rosters, rubric)
// always comes from the backend; nothing here is platform data.
import type { Challenge, Evaluation, Proposal } from './types';

export type RoundWork = {
  proposal: Proposal;
  submitted: boolean;
  confirmed?: boolean;
  evaluation?: Evaluation;
  evaluationStartedAt?: number;
  evaluationError?: string;
  messages: { question: string; reply: string }[];
};

export type Activity = {
  id: string;
  challenge: Challenge;
  group: string;
  time: string;
  instructions: string;
  evaluationGuidance: string;
  rounds: number;
  aid: string;
  participants: { id: number; name: string; members: string[] }[];
};

export type ProjectionSnapshot = {
  round: number;
  finished: boolean;
  teams: { name: string; proposal: Proposal | null; evaluation: Evaluation | null; evaluationStartedAt: number | null; evaluationFailed: boolean }[];
};

export const projectionKey = (id: string) => `aula-retos-proyeccion-${id}`;
