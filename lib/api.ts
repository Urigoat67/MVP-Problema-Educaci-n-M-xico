// HTTP client for the FastAPI backend. Types mirror backend/app/schemas.py 1:1.

// Empty (default) = same origin: app/api/v1/[...path]/route.ts proxies to BACKEND_URL.
// Set NEXT_PUBLIC_API_URL only to call the backend directly (needs CORS).
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? '').replace(/\/$/, '');
export const API_PREFIX = '/api/v1';
export const SESSION_EXPIRED_EVENT = 'aula:session-expired';

const TOKEN_KEY = 'aula.token';

// --- Types (schemas.py) -------------------------------------------------------
export type UserRole = 'admin' | 'director' | 'docente' | 'alumno';

/** UserOut */
export type AuthUser = {
  id: number;
  nombre_completo: string;
  username: string;
  email: string | null;
  rol: UserRole;
  plantel_id: number | null;
  activo: boolean;
  must_change_password: boolean;
  created_at: string;
  /** Only in GET /auth/me (MeOut). */
  school_name?: string | null;
};

/** PlantelOut */
export type PlantelInfo = {
  id: number;
  nombre: string;
  clave: string;
  activo: boolean;
  join_code: string | null;
  allow_self_registration: boolean;
  created_at: string;
};

/** Token */
export type TokenResponse = { access_token: string; token_type: string };

/** AuthResponse */
export type AuthResponse = TokenResponse & { user: AuthUser };

/** SchoolRegistrationOut */
export type SchoolRegistrationResponse = AuthResponse & { plantel: PlantelInfo };

/** UserRegistration (POST /auth/register). Only docente/alumno are accepted. */
export type UserRegistrationPayload = {
  full_name: string;
  username: string;
  email?: string | null;
  password: string;
  role: Extract<UserRole, 'docente' | 'alumno'>;
  school_code: string;
  group_id?: number | null;
  group_name?: string | null;
};

/** IndependentRegistration (POST /auth/register-independent): account without a school. */
export type IndependentRegistrationPayload = {
  email: string;
  password: string;
  role: Extract<UserRole, 'docente' | 'alumno'>;
  full_name?: string | null;
};

/** SchoolRegistration (POST /auth/register-school) */
export type SchoolRegistrationPayload = {
  school_name: string;
  school_code: string;
  full_name: string;
  username: string;
  email: string;
  password: string;
};

/** PasswordChange */
export type PasswordChangePayload = { current_password: string; new_password: string };

// --- Token storage (SSR safe) -------------------------------------------------
export function getStoredToken(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string): void {
  if (typeof window !== 'undefined') window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken(): void {
  if (typeof window !== 'undefined') window.localStorage.removeItem(TOKEN_KEY);
}

// --- Errors -------------------------------------------------------------------
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly detail?: unknown) {
    super(message);
    this.name = 'ApiError';
  }
}

type ValidationIssue = { loc?: (string | number)[]; msg?: string; type?: string; ctx?: Record<string, unknown> };

const FIELD_LABELS: Record<string, string> = {
  username: 'Usuario',
  password: 'Contraseña',
  new_password: 'Nueva contraseña',
  current_password: 'Contraseña actual',
  email: 'Correo',
  full_name: 'Nombre completo',
  school_name: 'Nombre de la escuela',
  school_code: 'Clave de la escuela',
  role: 'Rol',
  group_name: 'Grupo',
  group_id: 'Grupo',
};

function describeIssue(issue: ValidationIssue): string {
  const field = String(issue.loc?.[issue.loc.length - 1] ?? '');
  const label = FIELD_LABELS[field] ?? field;
  const ctx = issue.ctx ?? {};
  const reason = (() => {
    switch (issue.type) {
      case 'missing': return 'es obligatorio';
      case 'string_too_short': return `debe tener al menos ${ctx.min_length} caracteres`;
      case 'string_too_long': return `debe tener máximo ${ctx.max_length} caracteres`;
      case 'string_pattern_mismatch': return 'solo admite letras, números, punto, guion y guion bajo';
      case 'value_error': return field === 'email' ? 'no es un correo válido' : (issue.msg ?? 'no es válido');
      case 'enum': return 'no es una opción válida';
      default: return issue.msg ?? 'no es válido';
    }
  })();
  return label ? `${label}: ${reason}.` : `${reason}.`;
}

function messageFromDetail(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) return detail.map(issue => describeIssue(issue as ValidationIssue)).join(' ');
  if (status >= 500) return 'El servidor tuvo un problema. Intenta de nuevo en un momento.';
  return 'No se pudo completar la solicitud.';
}

// --- Fetch helpers ------------------------------------------------------------
export type ApiOptions = RequestInit & { auth?: boolean };

async function request(path: string, { auth = true, headers, ...init }: ApiOptions = {}): Promise<Response> {
  const finalHeaders = new Headers(headers);
  const token = auth ? getStoredToken() : null;
  if (token) finalHeaders.set('Authorization', `Bearer ${token}`);
  if (typeof init.body === 'string' && !finalHeaders.has('Content-Type')) {
    finalHeaders.set('Content-Type', 'application/json');
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, { ...init, headers: finalHeaders });
  } catch {
    throw new ApiError('No se pudo conectar con el servidor. Revisa tu conexión.', 0);
  }

  if (res.status === 401 && token) {
    clearStoredToken();
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null) as { detail?: unknown } | null;
    const message = res.status === 401 && token
      ? 'Tu sesión expiró. Inicia sesión de nuevo.'
      : messageFromDetail(body?.detail, res.status);
    throw new ApiError(message, res.status, body?.detail);
  }
  return res;
}

export async function apiFetch<T>(path: string, options?: ApiOptions): Promise<T> {
  const res = await request(path, options);
  if (res.status === 204) return undefined as T;
  return await res.json() as T;
}

function filenameFrom(disposition: string | null): string {
  if (!disposition) return 'descarga';
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (encoded) return decodeURIComponent(encoded[1]);
  return /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? 'descarga';
}

/** Binary download (e.g. .xlsx). Exposes headers like X-Import-Created / X-Import-Errors. */
export async function apiDownload(path: string, options?: ApiOptions): Promise<{ blob: Blob; filename: string; headers: Headers }> {
  const res = await request(path, options);
  return { blob: await res.blob(), filename: filenameFrom(res.headers.get('Content-Disposition')), headers: res.headers };
}

/** Docente/alumno without a school: only personal resources (backend permissions.is_independent). */
export function isIndependent(user: AuthUser): boolean {
  return user.plantel_id === null && (user.rol === 'docente' || user.rol === 'alumno');
}

/** Portal home for each role. Admin has no dedicated portal yet. */
export function homeForRole(role: UserRole): string {
  return { admin: '/', director: '/director', docente: '/docente', alumno: '/alumno' }[role];
}

// --- JSON helper for content and analytics endpoints --------------------------
/** JSON call under ``/api/v1`` with the stored token. With ``json`` it defaults to POST. */
export function api<T>(path: string, { method, json }: { method?: string; json?: unknown } = {}): Promise<T> {
  const init: ApiOptions = json === undefined ? { method } : { method: method ?? 'POST', body: JSON.stringify(json) };
  return apiFetch<T>(`${API_PREFIX}${path}`, init);
}
