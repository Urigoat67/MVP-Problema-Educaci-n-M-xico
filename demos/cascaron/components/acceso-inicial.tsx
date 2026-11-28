'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { demoUsers, routeForIdentifier, sessionKey } from './acceso-demo';

export function InitialAccess() {
  const router = useRouter();
  const [invalid, setInvalid] = useState(false);

  return <form className="card form section" onSubmit={event => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const role = routeForIdentifier(String(data.get('identifier')), String(data.get('password')));
    setInvalid(!role);
    if (role) {
      window.sessionStorage.setItem(sessionKey, role.name);
      router.push(role.href);
    }
  }}>
    <h2>Iniciar sesión</h2>
    <label>Identificador<input name="identifier" autoComplete="username" list="demo-identifiers" required /></label>
    <datalist id="demo-identifiers">{Object.values(demoUsers).map(value => <option key={value} value={value} />)}</datalist>
    <label>Contraseña<input name="password" type="password" autoComplete="current-password" required /></label>
    <p>Prueba con {Object.values(demoUsers).join(', ')}. Contraseña de demo <strong>AulaDemo2026</strong>.</p>
    {invalid && <p role="alert">Revisa el identificador y la contraseña de demo.</p>}
    <button className="action">Entrar</button>
  </form>;
}
