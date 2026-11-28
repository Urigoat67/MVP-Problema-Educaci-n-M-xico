// Shapes of the FastAPI responses. No platform data is defined in the frontend.

// Auth types (AuthUser, UserRole) live in lib/api.ts.

export type Criterion = { key: string; name: string; skill: string; max: number; field: string; help: string };
export type Option = { key: string; name: string };

export type Catalog = {
  criteria: Criterion[];
  max_score: number;
  subjects: string[];
  levels: { name: string; min: number }[];
  aids: Option[];
  modes: string[];
  current_period: string;
};

export type Proposal = Record<string, string>;

export type ChallengeSummary = { id: number; slug: string; title: string; subjects: string[] };
export type Challenge = ChallengeSummary & {
  reading: string | null;
  prompt: string;
  statement: string;
  examples: { proposal: Proposal; question: string }[];
  /** null = shared bank; otherwise the school that authored it. */
  plantel_id?: number | null;
  created_by?: number | null;
};

/** ChallengeCreate (POST /challenges) */
export type ChallengeInput = { title: string; subjects: string[]; prompt: string; reading?: string | null };

/** ClassReelOut (GET /reels/class/{group_id}) */
export type ClassReel = {
  reel_id: number;
  title: string;
  topic: string;
  status: string;
  duration: number | null;
  source: 'class' | 'lesson' | 'student';
  source_label: string;
  author_name: string | null;
  created_at: string;
  video_url: string | null;
};

export type Group = {
  id: number;
  nombre: string;
  grado: string | null;
  subject: string | null;
  schedule: string | null;
  student_count: number;
  docente_id?: number | null;
  plantel_id?: number;
  activo?: boolean;
};
export type Student = { id: number; nombre_completo: string };

export type PromptSection = { title: string; text: string };

export type Evaluation = {
  scores: Record<string, number>;
  observations: Record<string, string>;
  strength: string;
  next_step: string;
  source: 'ai' | 'demo';
  result_id?: number | null;
};

// Analytics -------------------------------------------------------------------
export type Alert = { type: string; message: string };
export type PeriodPoint = { period: string; score: number | null; participation: number; delivered: number; assigned: number };
export type Indicator = { key: string; name: string; current: number | null; initial: number | null };
export type Risk = 'high' | 'medium' | 'none' | 'no_data';

export type StudentProfile = {
  student_id: number;
  name: string;
  group: string | null;
  score: number | null;
  level: string;
  participation: number;
  trend: number | null;
  risk: Risk;
  periods: PeriodPoint[];
  subjects: Indicator[];
  skills: Indicator[];
  strength: Indicator | null;
  focus_area: Indicator | null;
  focus_subject: string | null;
  alerts: Alert[];
  recommendations: string[];
  goals: string[];
  suggested_challenge: ChallengeSummary | null;
  completed_challenges: number[];
};

export type StudentRow = {
  student_id: number;
  name: string;
  group_id: number;
  group: string;
  score: number | null;
  level: string;
  participation: number;
  trend: number | null;
  risk: Risk;
  focus_area: string | null;
  alerts: Alert[];
};

export type GroupSummary = {
  group_id: number;
  name: string;
  grade: string | null;
  teacher: string | null;
  students: number;
  score: number | null;
  level: string;
  participation: number;
  trend: number | null;
  at_risk: number;
};

export type Overview = {
  title: string;
  students: number;
  score: number | null;
  level: string;
  participation: number;
  trend: number | null;
  at_risk: number;
  level_distribution: Record<string, number>;
  periods: PeriodPoint[];
  subjects: Indicator[];
  skills: Indicator[];
  strategy: string | null;
  note: string;
};
export type GroupDashboard = Overview & { group: GroupSummary; rows: StudentRow[] };
export type SchoolDashboard = Overview & { groups: GroupSummary[]; priority: StudentRow[] };

export type RankingRow = { position: number; name: string; points: number; me: boolean };

// Lessons and illustrative videos ---------------------------------------------
export type Lesson = { id: number; group_id: number; title: string; topic: string; summary: string | null; level: string; created_at: string };
export type ContentType = 'challenge' | 'group' | 'lesson';
export type VideoStatus = 'none' | 'pending' | 'processing' | 'ready' | 'error' | 'stale' | 'expired';
export type ContentVideo = {
  content_type: ContentType;
  content_id: number;
  title: string;
  status: VideoStatus;
  can_regenerate: boolean;
  video_title: string | null;
  duration: number | null;
  error: string | null;
  video_url: string | null;
};
