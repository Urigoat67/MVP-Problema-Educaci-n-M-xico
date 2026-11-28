'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState, type FormEvent, type ReactNode } from 'react';
import { useAuth } from '@/components/auth-provider';
import { ApiError, homeForRole, type AuthUser, type PlantelInfo } from '@/lib/api';

export type AuthTab = 'login' | 'register' | 'school';
export type RegisterMode = 'school' | 'personal';

const TABS: { id: AuthTab; label: string }[] = [
  { id: 'login', label: 'Iniciar sesión' },
  { id: 'register', label: 'Crear cuenta' },
  { id: 'school', label: 'Registrar escuela' },
];

// Same rules as backend/app/schemas.py (Username, Password, school_code).
const USERNAME_PATTERN = '[a-zA-Z0-9._\\-]+';
const SCHOOL_CODE_PATTERN = '[A-Za-z0-9._\\-]+';
const PASSWORD_MIN = 8;

const DEMO_ACCOUNTS = [
  { label: 'Dirección', username: 'director.demo' },
  { label: 'Docente', username: 'docente.demo' },
  { label: 'Alumno', username: 'alumno.demo' },
];
const DEMO_PASSWORD = 'AulaDemo2026';

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Ocurrió un error inesperado. Intenta de nuevo.';
}

function text(form: FormData, name: string): string {
  return String(form.get(name) ?? '').trim();
}

/** Only same-site relative paths, to avoid open redirects via ?next=. */
export function safeNext(next: string | undefined): string | undefined {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : undefined;
}

function useSubmit() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run(action: () => Promise<void>) {
    setPending(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setPending(false);
    }
  }
  return { pending, error, setError, run };
}

function FormError({ message }: { message: string | null }) {
  return message ? <p className="form-error" role="alert">{message}</p> : null;
}

function PasswordFields({ label = 'Contraseña' }: { label?: string }) {
  return <>
    <label>{label}<input name="password" type="password" autoComplete="new-password" minLength={PASSWORD_MIN} maxLength={128} required /></label>
    <label>Confirmar contraseña<input name="password_confirm" type="password" autoComplete="new-password" minLength={PASSWORD_MIN} maxLength={128} required /></label>
    <p className="hint">Mínimo {PASSWORD_MIN} caracteres.</p>
  </>;
}

function passwordsMatch(form: FormData): boolean {
  return form.get('password') === form.get('password_confirm');
}

// --- Login --------------------------------------------------------------------
function LoginForm({ onDone }: { onDone(user: AuthUser): void }) {
  const { login } = useAuth();
  const { pending, error, run } = useSubmit();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(async () => onDone(await login(username, password)));
  }

  return <form className="form" onSubmit={submit}>
    <label>Usuario o correo<input name="username" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" autoCapitalize="none" spellCheck={false} required /></label>
    <label>Contraseña<input name="password" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></label>
    <FormError message={error} />
    <button className="action" disabled={pending}>{pending ? 'Iniciando sesión…' : 'Iniciar sesión'}</button>
    <details className="demo-accounts">
      <summary>Cuentas de demostración</summary>
      <p>Escuela Horizonte · contraseña <code>{DEMO_PASSWORD}</code></p>
      <div className="tool-row">
        {DEMO_ACCOUNTS.map(account => <button type="button" className="quiet" key={account.username}
          onClick={() => {setUsername(account.username); setPassword(DEMO_PASSWORD);}}>{account.label}</button>)}
      </div>
    </details>
  </form>;
}

// --- Register: with a school code or personal (no school) ---------------------------
function RegisterPanel({ initialMode, onDone }: { initialMode: RegisterMode; onDone(user: AuthUser): void }) {
  const [mode, setMode] = useState<RegisterMode>(initialMode);
  return <>
    <div className="segmented" role="group" aria-label="Tipo de cuenta">
      <button type="button" aria-pressed={mode === 'school'} onClick={() => setMode('school')}>Con mi escuela</button>
      <button type="button" aria-pressed={mode === 'personal'} onClick={() => setMode('personal')}>Sin escuela</button>
    </div>
    {mode === 'school' ? <SchoolCodeForm onDone={onDone} /> : <IndependentForm onDone={onDone} />}
  </>;
}

function RoleChoice({ role, onChange }: { role: 'alumno' | 'docente'; onChange(role: 'alumno' | 'docente'): void }) {
  return <fieldset className="role-choice">
    <legend>Soy</legend>
    {(['alumno', 'docente'] as const).map(option => <label key={option}>
      <input type="radio" name="role" value={option} checked={role === option} onChange={() => onChange(option)} />
      {option === 'alumno' ? 'Alumno' : 'Docente'}
    </label>)}
  </fieldset>;
}

function IndependentForm({ onDone }: { onDone(user: AuthUser): void }) {
  const { registerIndependent } = useAuth();
  const { pending, error, setError, run } = useSubmit();
  const [role, setRole] = useState<'alumno' | 'docente'>('alumno');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!passwordsMatch(form)) return setError('Las contraseñas no coinciden.');
    void run(async () => onDone(await registerIndependent({
      email: text(form, 'email'),
      password: String(form.get('password')),
      role,
    })));
  }

  return <form className="form" onSubmit={submit}>
    <p className="hint">Usa la plataforma por tu cuenta: retos, actividades, reels y tus apuntes privados.</p>
    <RoleChoice role={role} onChange={setRole} />
    <label>Correo<input name="email" type="email" maxLength={200} autoComplete="email" required /></label>
    <PasswordFields />
    <FormError message={error} />
    <button className="action" disabled={pending}>{pending ? 'Creando cuenta…' : 'Crear cuenta personal'}</button>
    <p className="hint">Entrarás con tu correo y contraseña.</p>
  </form>;
}

function SchoolCodeForm({ onDone }: { onDone(user: AuthUser): void }) {
  const { registerUser } = useAuth();
  const { pending, error, setError, run } = useSubmit();
  const [role, setRole] = useState<'alumno' | 'docente'>('alumno');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!passwordsMatch(form)) return setError('Las contraseñas no coinciden.');
    const email = text(form, 'email');
    const groupName = text(form, 'group_name');
    void run(async () => onDone(await registerUser({
      full_name: text(form, 'full_name'),
      username: text(form, 'username'),
      email: email || null,
      password: String(form.get('password')),
      role,
      school_code: text(form, 'school_code'),
      group_name: role === 'alumno' && groupName ? groupName : null,
    })));
  }

  return <form className="form" onSubmit={submit}>
    <RoleChoice role={role} onChange={setRole} />
    <label>Código de tu escuela<input name="school_code" minLength={3} maxLength={50} autoCapitalize="characters" spellCheck={false} placeholder="Ej. ESC-7X9K" required /></label>
    <p className="hint">Pídeselo a tu dirección o docente.</p>
    <label>Nombre completo<input name="full_name" maxLength={200} autoComplete="name" required /></label>
    <label>Usuario<input name="username" minLength={3} maxLength={50} pattern={USERNAME_PATTERN} title="Letras, números, punto, guion o guion bajo" autoComplete="username" autoCapitalize="none" spellCheck={false} required /></label>
    <label>Correo{role === 'alumno' && ' (opcional)'}<input name="email" type="email" maxLength={200} autoComplete="email" required={role === 'docente'} /></label>
    {role === 'alumno' && <label>Grupo (opcional)<input name="group_name" maxLength={100} placeholder="Ej. 5° A" /></label>}
    {role === 'docente' && <p className="hint">Tu dirección te asignará a tus grupos.</p>}
    <PasswordFields />
    <FormError message={error} />
    <button className="action" disabled={pending}>{pending ? 'Creando cuenta…' : 'Crear cuenta'}</button>
  </form>;
}

// --- Register school ------------------------------------------------------------
function SchoolForm({ onDone }: { onDone(user: AuthUser, school: PlantelInfo): void }) {
  const { registerSchool } = useAuth();
  const { pending, error, setError, run } = useSubmit();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!passwordsMatch(form)) return setError('Las contraseñas no coinciden.');
    void run(async () => {
      const { user, school } = await registerSchool({
        school_name: text(form, 'school_name'),
        school_code: text(form, 'school_code'),
        full_name: text(form, 'full_name'),
        username: text(form, 'username'),
        email: text(form, 'email'),
        password: String(form.get('password')),
      });
      onDone(user, school);
    });
  }

  return <form className="form" onSubmit={submit}>
    <h3>Tu escuela</h3>
    <label>Nombre de la escuela<input name="school_name" maxLength={200} required /></label>
    <label>Clave del centro de trabajo (CCT)<input name="school_code" minLength={3} maxLength={50} pattern={SCHOOL_CODE_PATTERN} title="Letras, números, punto, guion o guion bajo" autoCapitalize="characters" spellCheck={false} placeholder="Ej. 09DPR1234X" required /></label>
    <h3>Tu cuenta de dirección</h3>
    <label>Nombre completo<input name="full_name" maxLength={200} autoComplete="name" required /></label>
    <label>Usuario<input name="username" minLength={3} maxLength={50} pattern={USERNAME_PATTERN} title="Letras, números, punto, guion o guion bajo" autoComplete="username" autoCapitalize="none" spellCheck={false} required /></label>
    <label>Correo<input name="email" type="email" maxLength={200} autoComplete="email" required /></label>
    <PasswordFields />
    <FormError message={error} />
    <button className="action" disabled={pending}>{pending ? 'Registrando escuela…' : 'Registrar escuela'}</button>
  </form>;
}

function SchoolCreated({ school, onContinue }: { school: PlantelInfo; onContinue(): void }) {
  return <div className="form">
    <h2>¡{school.nombre} ya está registrada!</h2>
    <p>Comparte este código con tus docentes y alumnos para que creen su cuenta:</p>
    <p className="join-code">{school.join_code ?? school.clave}</p>
    <p className="hint">También pueden usar la clave {school.clave}.</p>
    <button className="action" type="button" onClick={onContinue}>Ir a mi portal</button>
  </div>;
}

// --- Change password -------------------------------------------------------------
export function ChangePasswordForm({ onDone, required = false }: { onDone(): void; required?: boolean }) {
  const { changePassword } = useAuth();
  const { pending, error, setError, run } = useSubmit();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!passwordsMatch(form)) return setError('Las contraseñas no coinciden.');
    void run(async () => {
      await changePassword(String(form.get('current_password')), String(form.get('password')));
      onDone();
    });
  }

  return <form className="form" onSubmit={submit}>
    <h2>Cambia tu contraseña</h2>
    {required && <p className="callout">Tu contraseña es temporal. Crea una nueva para continuar.</p>}
    <label>Contraseña actual<input name="current_password" type="password" autoComplete="current-password" required /></label>
    <PasswordFields label="Nueva contraseña" />
    <FormError message={error} />
    <button className="action" disabled={pending}>{pending ? 'Guardando…' : 'Guardar contraseña'}</button>
  </form>;
}

// --- Container ---------------------------------------------------------------------
export function AuthForms({ initialTab = 'login', registerMode = 'school', next, aside }: {
  initialTab?: AuthTab; registerMode?: RegisterMode; next?: string; aside?: ReactNode;
}) {
  const router = useRouter();
  const { user } = useAuth();
  const [tab, setTab] = useState<AuthTab>(initialTab);
  const [createdSchool, setCreatedSchool] = useState<PlantelInfo | null>(null);

  function goHome(target: AuthUser) {
    router.push(safeNext(next) ?? homeForRole(target.rol));
  }

  function finish(target: AuthUser) {
    if (!target.must_change_password) goHome(target);
  }

  const body = (() => {
    if (user?.must_change_password) return <ChangePasswordForm required onDone={() => goHome(user)} />;
    if (createdSchool && user) return <SchoolCreated school={createdSchool} onContinue={() => goHome(user)} />;
    return <>
      {user && <p className="callout signed-in">Ya iniciaste sesión como {user.username}. <button type="button" className="quiet" onClick={() => goHome(user)}>Ir a mi portal</button></p>}
      <div className="tabs" role="tablist" aria-label="Acceso">
        {TABS.map(item => <button key={item.id} type="button" role="tab" aria-selected={tab === item.id} aria-pressed={tab === item.id}
          onClick={() => setTab(item.id)}>{item.label}</button>)}
      </div>
      {tab === 'login' && <LoginForm onDone={finish} />}
      {tab === 'register' && <RegisterPanel initialMode={registerMode} onDone={finish} />}
      {tab === 'school' && <SchoolForm onDone={(_, school) => setCreatedSchool(school)} />}
    </>;
  })();

  return <section className="demo-login auth-panel" aria-label="Acceso a Aula de Retos">
    {aside ?? <div className="hero">
      <p className="eyebrow">Aula de Retos</p>
      <h1>{tab === 'school' ? 'Registra tu escuela' : tab === 'register' ? 'Crea tu cuenta' : 'Bienvenido de vuelta'}</h1>
      <p>{tab === 'school'
        ? 'Da de alta tu plantel en minutos y comparte el código con tu comunidad.'
        : tab === 'register'
          ? 'Únete a tu escuela con su código o úsala por tu cuenta, sin escuela.'
          : 'Ingresa con tu usuario o correo.'}</p>
    </div>}
    <div className="card">
      {body}
      <p className="auth-footer"><Link href="/">Volver al inicio</Link></p>
    </div>
  </section>;
}
