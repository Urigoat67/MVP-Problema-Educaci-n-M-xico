# STATUS — Backend Aula de Retos
Última actualización: 2026-11-28

Tests: `cd backend && .venv/bin/pytest -q` → **130** (sin `reel_core`: 82; `reel_core` 48). En Windows fallan 2 de `reel_core` (SIGALRM/encoding de stderr; solo POSIX), igual que en `main`. Analítica: `tests/test_analytics.py` (22, incluye cuentas sin escuela: analítica vacía, nunca 403). bcrypt a 4 rondas solo en tests (`conftest.fast_bcrypt`).

## Hecho
- [x] **Carga por Excel en Dirección → Gestión escolar**: tarjetas "Subir alumnos" y "Subir profesores" con "Descargar ejemplo" (`GET /users/excel-template?rol=alumno|docente`, sin columna `rol`) y carga (`POST /users/import-excel?rol=`), que descarga el Excel de credenciales; botón de padrón (`/users/export-excel`). Sin `?rol` todo funciona como antes.
- [x] **Reels de la clase**: `GET /reels/class/{group_id}` (admin/director/docente titular) junta el video de la clase, los de sus lecciones y los reels que crearon sus alumnos, con URL firmada si están listos. Front: sección "Reels de la clase" en `ClassPanel` (docente). `/reels` ahora manda el token si hay sesión (el reel queda a nombre del alumno) y reproduce con URL firmada; sin sesión, igual que antes.
- [x] **Del cascarón (`demos/cascaron`)**, portado al backend real: (1) banco de retos por escuela: `challenges.plantel_id`/`created_by` (aditivo), `POST /challenges` (docente/director → su plantel; admin → banco compartido), `DELETE /challenges/{id}` (soft; autor o director); lecturas por id (`evaluations`, `videos`) respetan el plantel (404 ajeno); sugerencias de analítica solo usan el banco compartido. (2) Dirección → "Gestión escolar": crear grupo y asignar docente sobre `/grupos` + `/users?rol=docente`. No se portaron: documentos institucionales y guías (en la demo solo guardaban el nombre del archivo en localStorage), publicación de evaluaciones por periodo y entregas con evidencia (requieren modelo de actividades/entregas: pendiente).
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
- [x] **Analítica educativa** (`services/analytics.py`, pandas/numpy): perfil por alumno (nivel, puntaje, tendencia por periodo, participación, habilidades por criterio de rúbrica, materias, fortaleza/área de mejora, alertas explicables, riesgo, recomendaciones y metas), tableros de grupo, docente (sus grupos) y plantel (dirección), clasificación del alumno (compañeros solo con iniciales). Router `/api/v1/analytics/*`.
- [x] **Dominio escolar**: banco de retos `challenges` (con ejemplos demo ya evaluados), `challenge_results` (rúbrica comprensión/datos/operaciones/conclusión), `grupos.subject`/`schedule`, roster `GET /grupos/{id}/alumnos`, `/auth/me` con `school_name`. Catálogo público `GET /catalog` (rúbrica, materias, niveles, ayudas): el front no define datos.
- [x] **Evaluación con IA en el backend** (`services/evaluation.py`, mismo cliente LLM que reels): `/evaluations` (+ `/prompt`, `/hint`). Si la envía un alumno, el resultado se guarda; el alumno **no** puede capturar puntajes (`POST /results` solo staff).
- [x] Seed demo (`demo_seed.py` + `demo_content.py`): 12 grupos, 3 docentes, 240 alumnos, 23 retos, 3 periodos de resultados deterministas; `alumno.demo` en `5° A`.
- [x] **Videos ilustrativos por reto, clase y lección** (`services/content_videos.py`, routers `/videos`, `/lessons`): tabla `content_videos` (UQ `content_type, content_id`) liga cada contenido a un reel del core. Se genera **una sola vez** al primer pedido (cualquiera con acceso) y todos reutilizan el mp4; solo se regenera si falló, quedó colgado (> 20 min en `pending/processing`), su archivo desapareció (disco efímero) o el docente lo fuerza (`?regenerate=true`). Reproducción con URL firmada de `/media` (sirve en `<video src>` y a través del proxy de Next). Tabla `lessons` (lecciones por grupo; el `topic` alimenta el video); seed con 2 lecciones por clase. Front: sección de video en cada reto, pestaña «Mis clases» del alumno, «Lecciones y videos» del docente. Tests `tests/test_videos.py` (9).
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
- Front en producción = export estático de Next (`output: 'export'`) servido por FastAPI (`mount_frontend`, `FRONTEND_DIR`); el contenedor ya no ejecuta Node (~100 MB menos). La query (`/login?tab=`, `/docente/proyectar?reto=`) se lee en cliente con `useSearchParams`. Se eliminó el proxy `app/api/v1/[...path]`.
- Memoria (contenedor único, sin Node): front estático servido por uvicorn; analítica en Python puro (sin pandas/numpy, salida idéntica verificada contra la versión anterior en la escuela demo); `edge_tts` lazy; `MALLOC_ARENA_MAX=2`. Medido: proceso único ~113 MB (antes ~270 MB entre API y Node). Video: 540x960@20, x264 `ultrafast -tune zerolatency -threads 1` → ffmpeg pico ~110 MB (antes ~630 MB con 720x1280 `veryfast`, causa del OOM); renders en cola (`REEL_MAX_CONCURRENT=1`) y con `oom_score_adj=1000` (si falta RAM muere el render, no la API). Con 256 MB la app cabe, pero API + ffmpeg + worker de render ronda el límite: para generar videos con margen, 512 MB.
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

- Analítica: reglas explícitas, sin datos socioeconómicos; la IA no decide niveles. Cortes de nivel 45/60/75 (0-100); alerta por nivel bajo, descenso ≤ −3 pts/periodo, participación < 60 % o materia < 45; riesgo alto con ≥ 2 alertas. Banco de retos global (no por plantel): solo material didáctico, público.
- Sin clave LLM, `/evaluations` solo responde las propuestas demo guardadas en el reto (503 en otro caso).

## Pendiente (MVP fase 1)
- [x] Front conectado al API: login real (`/auth/login` + `/auth/me`, token en localStorage), tableros de dirección/docente/alumno (`components/tableros.tsx`, gráficas SVG sin dependencias), banco de retos, roster, evaluación y pistas vía backend. Se retiraron `app/api/evaluar` y los datos de `lib/`. El build del front necesita `NEXT_PUBLIC_API_URL` (build arg del `Dockerfile`).
- [ ] Validar en el despliegue de Foundathyon: `NEXT_PUBLIC_API_URL` del front, `CORS_ORIGINS` del backend con el dominio del front, `LLM_API_KEY` para evaluar propuestas nuevas.
- [ ] Probar analítica y seed contra PostgreSQL 16 real (DDL verificado con el dialecto; no hubo Docker en la laptop).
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
