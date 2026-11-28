# STATUS — Backend Aula de Retos
Última actualización: 2026-11-28

Tests: `cd backend && .venv/bin/pytest -q` → **103 passed** (auth 4, roles 2, reels 5, reel_core 48, school_registration 11, excel_users 6, permissions 12, media 17). bcrypt a 4 rondas solo en tests (`conftest.fast_bcrypt`).

## Hecho
- [x] FastAPI + CORS + `/health`; modelos `planteles`, `usuarios`, `grupos`, `alumno_grupo`, `reels`; auth JWT + bcrypt; seed demo idempotente; Docker dev/prod.
- [x] Reels en `BackgroundTasks` (guion LLM/fallback → edge-tts → Pillow → ffmpeg).
- [x] **Reels v2** (`services/guion.py`, `render.py`, `reels.py`): 5-7 escenas con arco (`gancho→contexto→explicacion→ejemplo→dato→cierre`), **cada escena con su propio código** `render_escena(draw, t, p, W, H)` + helpers (`fondo`, `texto`, `flecha`, `estrella`, `ease`…); overlay fijo legible (título, subtítulo animado, etiqueta del tipo, barra de progreso, crossfade). Duración **15-30 s** garantizada (`fit_timeline`: acelera voz hasta +25 %, recorta escenas intermedias, rellena pausas; ffmpeg `-t` tope). Escena con código malo → solo esa cae a plantilla animada por tipo.
- [x] **Organizaciones**: `Plantel.join_code` (`ESC-XXXX`, demo `DEMO-2026`) + `allow_self_registration`; `Usuario.must_change_password`; índices `(plantel_id, rol)`, `(plantel_id, nombre)`.
- [x] **Auth**: `register-school` (plantel + director atómico, devuelve token), `register` (docente/alumno por `clave` o `join_code`), login con username **o** email, `change-password`.
- [x] **Excel** (`services/excel_users.py`, openpyxl en memoria): plantilla, import masivo con credenciales descargables y errores por fila, export de padrón, reset masivo de contraseñas.
- [x] **RBAC/tenant centralizado** (`app/permissions.py`); cerrados **S1–S8** (ver abajo) con tests de ataque en `tests/test_permissions.py`.
- [x] **Storage unificado**: tabla `media_assets` (solo apuntadores), `services/storage.py` (`LocalFileStore` activo + `S3FileStore` plug-and-play con `STORAGE_BACKEND=s3`), router `/api/v1/media` (upload con WebP, external-link, presign-upload, list, url firmada, file con Range, delete), reels guardan su mp4 vía storage + `media_asset_id`. Tests en `tests/test_media.py` (17; S3 con cliente fake).
- [x] **PostgreSQL 16**: `psycopg[binary]`, `normalize_database_url`, pool moderado; compose dev/prod con `postgres:16-alpine` + volumen `aula-media`. `GET /ready` (DB + storage). Dockerfile no-root con `PORT`/`WEB_CONCURRENCY`. Guía `docs/DEPLOY-FOUNDATHYON.md`.
- [x] **Cuentas sin escuela**: `POST /auth/register-independent` (`email`, `password`, `role` docente|alumno; `full_name` opcional) → usuario con `plantel_id NULL`, `username` derivado del correo (`unique_username`). `permissions.is_independent()` abre solo recursos personales (reels propios, media propia forzada a `private`); usuarios/grupos/planteles siguen 403. Front: apartado "Sin escuela" en Crear cuenta (`/login?tab=personal`). Tests `tests/test_independent.py`.
- [x] **Front auth real** (Next.js, sin deps nuevas): `lib/api.ts` (`apiFetch`/`apiDownload`, `ApiError` con mensajes es-MX de errores Pydantic, token en `localStorage` `aula.token`, evento `aula:session-expired` en 401), `components/auth-provider.tsx` (`useAuth`), `/login` con pestañas Iniciar sesión / Crear cuenta (docente-alumno con código) / Registrar escuela (muestra `join_code`), cambio forzado si `must_change_password`, `RoleGate` en `/docente` `/alumno` `/director` (reemplaza `acceso-demo.tsx`), `SessionMenu` en el header. `NEXT_PUBLIC_API_URL` como build arg en `Dockerfile` raíz y compose.
- [x] Migración aditiva `db.add_missing_columns()` para DBs SQLite existentes (probado contra esquema viejo: columnas, índices y backfill de `join_code`).

## Huecos de seguridad
| # | Estado | Nota |
| --- | --- | --- |
| S1 reels sin auth | ✅ | `get_reels_user`; `user_id` = autor; aislado por plantel del autor (404 ajeno). Configurable `REELS_REQUIRE_AUTH`. |
| S2–S5 grupos (docente_id/alumno sin validar, docente sobre grupos ajenos) | ✅ | `get_plantel_member`, `ensure_can_manage_group`. |
| S6 director sobre director/admin | ✅ | `ensure_can_manage_user`. |
| S7 `None == None` | ✅ | `tenant_id()` → 403. |
| S8 email duplicado = 500; no-admin sin plantel | ✅ | 409 / 422. |
| S9 `exec()` de código LLM | ✅ mitigado | Worker aparte `python -I render.py` **sin env** (sin `SECRET_KEY`/DB/S3), validación `ast` allowlist (sin import/while/try/clases/`_`/`.format`/`gi_`/`f_`…), builtins mínimos, `range`≤2000, SIGALRM 0.5 s por cuadro, RLIMIT_AS 1.5 GB / CPU 300 s, timeout 300 s; si el worker muere se reintenta solo con plantillas. No es un sandbox perfecto: si se necesita más, contenedor dedicado sin red. |
| S10 defaults inseguros en `config.py` | ⏳ | Fallar al arrancar en prod si `SECRET_KEY`/`SEED_ADMIN_PASSWORD` son default. |
| S11 endpoints públicos sin rate limit (`login`, `register*`) | ⏳ | Fuerza bruta / spam de escuelas. Opción ligera: limitador en memoria por IP o en el proxy de Foundathyon. |
| S12 `join_code` no rotable | ⏳ | Si se filtra, hoy solo queda apagar `allow_self_registration`. Agregar `POST /planteles/{id}/rotate-join-code`. |

## Decisiones
- Cuenta independiente = docente/alumno con `plantel_id NULL`. Director/admin nunca son "independientes": un director sin plantel sigue bloqueado (S7). Pendiente: unirse después a una escuela con código (hoy necesitaría otra cuenta).
- Reels: el subtítulo/título los dibuja el overlay, no la IA (legibilidad garantizada); la IA solo ilustra entre y=170-860. Render E2E en Docker **no verificado** (se canceló por tiempo en la laptop): validar en el primer deploy.
- Media: `object_key` **no** es unique (el mismo link externo lo pueden registrar varios); las keys locales/S3 son UUID. Docente ve notas de alumnos de sus grupos aunque sean `private` (supervisión); `private` sí oculta a compañeros y a otros docentes. Delivery local con URL firmada (equivalente local de una presigned URL). Archivo perdido (disco efímero) → 404, nunca 500; el reel no se marca `expired` (GET sin efectos).
- Compose: `docker-compose` v1.29 (el instalado) no soporta interpolación anidada → prod arma `DATABASE_URL` con `POSTGRES_HOST/PORT/USER/PASSWORD/DB`.
- Login: si el identificador contiene `@` busca por email, si no por username (usernames no admiten `@` → sin ambigüedad).
- `clave` y `join_code` comparten espacio único: `school_code` puede ser cualquiera de los dos sin ambigüedad.
- Docente auto-registrado **no** puede ligarse a un grupo (403): evitaría que cualquiera con el código se vuelva titular de un grupo con alumnos. Lo asigna el director.
- Docente puede crear grupos solo propios (`docente_id` forzado a él); renombra los suyos, no reasigna ni desactiva.
- Import Excel: errores por fila sin savepoints (validación previa) → una sola transacción; `hash_many` paraleliza bcrypt (≈1000 filas viables).
- Reset masivo todo-o-nada: un solo objetivo ajeno/privilegiado → 403 sin cambios.
- Reels ajenos → 404 (no revelar existencia); resto del API mantiene 403 "Fuera de tu plantel." por compatibilidad.
- `app/reels/page.tsx` no se tocó: dev compose usa `REELS_REQUIRE_AUTH=false`. En ese modo el anónimo solo ve reels anónimos.

## Pendiente (MVP fase 1)
- [ ] Front: consumir API real (login, `register-school`, `register`, forzar cambio si `must_change_password`, descarga Excel leyendo `X-Import-*`) y mandar token en `/reels` (video: token por query o URL firmada) → luego `REELS_REQUIRE_AUTH=true` en todos lados.
- [ ] S10–S12.
- [ ] Alembic al haber datos reales en Postgres (hoy `create_all` + `add_missing_columns`).
- [ ] Media: validar `entity_type`/`entity_id` contra entidades reales cuando existan actividades/entregas; límite de cuota por plantel; limpieza de presign-upload que nunca se completó.
- [ ] Front: usar `GET /media/{id}/url` (URL firmada) para `<img>`/`<video>`.
- [ ] Dominio escolar: banco de problemas/rúbricas, actividades, entregas, valoraciones.
- [ ] Despliegue en Foundathyon (HTTPS, volumen de media).

## Bugs / notas
- `tests/conftest.py` no corre `lifespan` (sin `with TestClient`) → el seed no corre en tests.
- Import Excel lee celdas con `data_only=True`: una fórmula sin valor cacheado llega vacía (fila con error "obligatorio").

## Siguiente paso inmediato
Conectar el front a `/auth/*` y `/users/*-excel`; después S10 (arranque seguro en prod) y S11 (rate limit).
