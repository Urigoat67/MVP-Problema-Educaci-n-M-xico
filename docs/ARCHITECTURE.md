# ARCHITECTURE — Aula de Retos
Última actualización: 2026-11-28

## Diagrama
```
 Navegador
    │
    ▼
 Next.js 16 (:3000)  app/ components/ lib/
    │   ├─ portales docente/alumno/dirección ──fetch (Bearer)──┐  sin datos locales:
    │   └─ /reels page ──fetch──────────────────────────────┤  todo sale del API
    │                                                       │  (NEXT_PUBLIC_API_URL)
    ▼                           ▼
 FastAPI (:8000)  backend/app/main.py   prefix /api/v1
    ├─ routers/ auth · users · planteles · grupos · reels · media · challenges · evaluations · results · analytics
    ├─ services/analytics.py (pandas: perfiles, tableros, alertas) · services/evaluation.py (LLM + rúbrica, reemplaza /api/evaluar) · catalog.py
    ├─ permissions.py (RBAC + tenant, ÚNICO lugar de reglas)   deps.py (JWT → Usuario, require_roles)
    ├─ security.py (bcrypt, PyJWT)
    ├─ services/credentials.py (join_code, password temporal, username único, hash paralelo)
    ├─ services/excel_users.py (openpyxl en memoria: plantilla, import, padrón, reset)
    ├─ services/reels.py ── BackgroundTasks ──► guion.py (LLM, 5-7 escenas c/código) · tts.py
    │                        └─► worker `python -I render.py` (sin env) ──raw rgb24──► ffmpeg (-t 30)
    ├─ SQLAlchemy 2.0 ──► PostgreSQL 16 (Docker/prod, psycopg 3) · SQLite (tests / local sin Docker)
    └─ services/storage.py  StorageBackend ──► LocalFileStore (MEDIA_DIR, hoy) | S3FileStore (S3/R2/MinIO)

 PostgreSQL ── media_assets (solo apuntador) ──► StorageBackend ──► local | s3 | external_url (0 bytes)
```

## Modelo de datos (`backend/app/models.py`)
| Tabla | Columnas clave | Relaciones / índices |
| --- | --- | --- |
| `planteles` | id, nombre, clave (unique), activo, **join_code** (unique, null), **allow_self_registration** (def. true) | 1─N usuarios, 1─N grupos |
| `usuarios` | id, plantel_id (FK, null solo admin), nombre_completo, username (unique), email (unique, null), password_hash, rol, activo, **must_change_password** (def. false) | idx `(plantel_id, rol)` |
| `grupos` | id, plantel_id (FK), docente_id (FK usuarios, null), nombre, grado, activo | idx `(plantel_id, nombre)` |
| `alumno_grupo` | alumno_id, grupo_id (FK CASCADE), UQ(alumno_id, grupo_id) | puente |
| `reels` | id, user_id (FK, se llena con el autor), tema, nivel, titulo, status, file_path (legacy; en nuevos = object_key), duracion, error, **media_asset_id** (FK SET NULL) | plantel vía autor |
| `media_assets` | id (UUID str36), plantel_id (FK CASCADE), owner_id (FK SET NULL), category (`content_photo\|student_note\|submission_attachment\|reel_video`), entity_type/entity_id, storage_provider (`local\|s3\|external_url`), bucket, object_key (idx, **no unique**: dos docentes pueden ligar el mismo video), original_filename, mime_type, size_bytes, visibility (`private\|plantel\|public`), title, notes_text, created_at | idx `(plantel_id, category)`, `(entity_type, entity_id)`. **Cero BYTEA.** |

| `grupos` (+) | **subject**, **schedule** (null) | clase que se imparte al grupo |
| `challenges` | id, slug (unique), title, subjects (JSON), reading (null), prompt, examples (JSON: propuesta demo + evaluación), active | banco global de retos |
| `challenge_results` | id, student_id (FK CASCADE), group_id (FK CASCADE), challenge_id (FK SET NULL), challenge_title, subject, period, recorded_at, delivered, understanding/data/strategy/conclusion (int null), source (`teacher\|ai\|demo`), recorded_by (FK SET NULL) | idx `(group_id, period)`; plantel vía grupo |

| `lessons` | id, group_id (FK CASCADE), title, topic, summary (null), level, created_by (FK SET NULL), active | lección de una clase |
| `content_videos` | id, content_type (`challenge\|group\|lesson`), content_id, reel_id (FK reels SET NULL), requested_by, created_at, updated_at | **UQ (content_type, content_id)**: un video por contenido, cache compartido |

`clave` y `join_code` comparten espacio de nombres (ninguno puede repetir al otro) porque `/auth/register` acepta cualquiera de los dos como `school_code`. `join_code` = `ESC-XXXX` (alfabeto sin 0/O/1/I/L); demo = `DEMO-2026`.

**Esquema**: `init_db()` = `create_all` + `db.add_missing_columns()` (solo **agrega** columnas/índices nuevos a tablas existentes; nunca borra/renombra). `seed()` rellena `join_code` faltantes. Alembic al pasar a Postgres con datos reales.

## Endpoints activos (`/api/v1`) — permisos en `PERMISSIONS.md`
| Método | Ruta | Notas |
| --- | --- | --- |
| GET | `/health` (sin prefix) | liveness `{"status":"ok"}` |
| GET | `/ready` (sin prefix) | `SELECT 1` + storage → 200 `{status, database, storage, storage_provider}` / 503 |
| POST | `/auth/login` | form OAuth2; `username` acepta username **o** email (`strip().lower()`) → `Token` |
| GET | `/auth/me` | `UserOut` (incluye `must_change_password`) |
| POST | `/auth/register-school` | `{school_name, school_code, full_name, username, email, password}` → 201 `{access_token, token_type, user, plantel}`; transacción única; 409 duplicados |
| POST | `/auth/register` | `{full_name, username, email?, password, role: docente\|alumno, school_code, group_id?\|group_name?}` → 201 `{access_token, user}`; email obligatorio para docente; grupo solo alumno |
| POST | `/auth/register-independent` | `{email, password, role: docente\|alumno, full_name?}` → 201 `{access_token, token_type, user}`; sin escuela (`plantel_id` NULL), `username` derivado del correo; 409 correo duplicado |
| GET | `/reels/class/{group_id}` | reels ya generados de una clase (video de clase, lecciones, alumnos) → `ClassReelOut[]` con `video_url` firmada |
| POST/DELETE | `/challenges`, `/challenges/{id}` | banco de retos por escuela (`ChallengeCreate`: `title`, `subjects`, `prompt`, `reading?`) |
| POST | `/auth/change-password` | `{current_password, new_password}` → apaga `must_change_password` |
| GET/POST | `/users` | filtros `rol`, `plantel_id` (admin) |
| GET | `/users/excel-template` | `plantilla_usuarios_aula.xlsx` (hojas `Usuarios`, `Instrucciones`) |
| POST | `/users/import-excel` | multipart `file` (.xlsx ≤ 5 MB, ≤ 1000 filas), `?plantel_id` (admin) → `credenciales_generadas_<clave>.xlsx` + headers `X-Import-Created`, `X-Import-Errors` |
| GET | `/users/export-excel` | `padron_usuarios_<clave>.xlsx` (sin contraseñas) |
| POST | `/users/reset-passwords-excel` | `{user_ids: [...], grupo_id?}` → `credenciales_restablecidas_<clave>.xlsx` |
| GET/PATCH/DELETE | `/users/{id}` | DELETE = soft (`activo=false`); PATCH de password por otro → `must_change_password=true` |
| GET/POST | `/planteles` | POST genera `join_code` si no viene |
| GET/PATCH | `/planteles/{id}` | `allow_self_registration` editable |
| GET/POST | `/grupos` · GET/PATCH `/grupos/{id}` | |
| POST/DELETE | `/grupos/{id}/alumnos/{alumno_id}` | 201 / 204, 409 duplicado, 400 alumno ajeno |
| POST/GET | `/reels`, `/reels/{id}`, `/reels/{id}/video` | auth según `REELS_REQUIRE_AUTH`; video: s3 → 307, local → FileResponse, archivo perdido → 404 |
| POST | `/media/upload` | multipart `file`, `category`, `visibility`, `entity_type?`, `entity_id?`, `title?`, `notes_text?`, `plantel_id?` (admin) → 201 `MediaAssetOut` (+`dispatch_url`). 415 tipo/firma, 413 tamaño, 400 imagen dañada |
| POST | `/media/external-link` | JSON `{url (https), category, ...}` → apuntador `external_url` |
| POST | `/media/presign-upload` | s3: crea apuntador + PUT presignada; local → 501 |
| GET | `/media` | filtros `category`, `entity_type`, `entity_id`, `owner_id`, `plantel_id` (admin), `limit`≤500, `offset` |
| GET | `/media/{id}/url` | `{asset_id, provider, url, mime_type, expires_in}`; local → `/media/{id}/file?signature=<jwt 15 min>` |
| GET | `/media/{id}/file` | Bearer **o** `?signature=`; local → FileResponse inline (Range/206, `Cache-Control: private, max-age=3600`, `nosniff`); s3/external → 307 |
| DELETE | `/media/{id}` | 204; borra objeto (tolerante) + fila; desliga `reels.media_asset_id` |

| GET | `/catalog` | público: criterios de rúbrica, materias, niveles, ayudas, modalidades, periodo actual |
| GET | `/challenges`, `/challenges/{slug}` | público; filtro `subject` |
| POST | `/evaluations` · `/evaluations/prompt` · `/evaluations/hint` | `{challenge_id, proposal{criterio: texto}, question}`; alumno → guarda `challenge_results` |
| GET/POST | `/results` | POST staff `{student_id, group_id, challenge_title, subject, period?, delivered, understanding..conclusion}`; GET por `student_id`/`group_id` |
| GET | `/analytics/students/me` · `/students/me/ranking` · `/students/{id}` | perfil (nivel, tendencia, habilidades, alertas, metas, reto sugerido) |
| GET | `/analytics/groups/{id}` · `/analytics/teacher` · `/analytics/school` | tableros con distribución de niveles, evolución, alumnos prioritarios |
| GET | `/grupos/{id}/alumnos` | roster (staff con acceso al grupo) |
| GET/POST | `/lessons` · DELETE `/lessons/{id}` | lecciones por grupo (`group_id`, `title`, `topic`, `summary?`, `level`); DELETE = soft |
| GET | `/videos/{challenge\|group\|lesson}/{id}` | estado (`none\|pending\|processing\|ready\|error\|stale\|expired`), `video_url` firmada si `ready`; nunca genera |
| POST | `/videos/{type}/{id}` (`?regenerate=true`) | genera una sola vez con el core de reels (`BackgroundTasks`); si ya existe o se está generando, lo reutiliza |

CORS expone `Content-Disposition`, `X-Import-Created`, `X-Import-Errors` (el front puede leer nombre de archivo y mostrar el toast).

## Flujo Excel (import)
1. Director baja plantilla → llena `nombre_completo | rol | grupo | grado | email`.
2. `POST /users/import-excel`: `read_import_rows` (openpyxl `read_only`, ignora filas vacías) → `_validate_row` por fila (rol ∈ docente/alumno, email válido/único) → errores quedan como `ERROR` con motivo y **no** frenan las demás.
3. Válidas: `unique_username` (`sofia.mendez`, `sofia.mendez.2`), `generate_temp_password` (`XXXX-XXXX-XX`, 10 chars legibles), `hash_many` (bcrypt en hilos), `must_change_password=True`; grupo buscar-o-crear (case-insensitive) en el plantel; alumno → `alumno_grupo`; docente → titular si el grupo no tiene.
4. Se arma el `.xlsx` (`Credenciales` + `Resumen` con advertencia) en `BytesIO`, `commit`, respuesta. Las contraseñas en claro nunca tocan disco ni DB.

## Configuración (`config.py`, env / `.env`)
`DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES` (480), `CORS_ORIGINS`, `SEED_ADMIN_USERNAME/PASSWORD`, `REELS_REQUIRE_AUTH` (true; dev compose = false), `MEDIA_DIR`, `STORAGE_BACKEND`, `MEDIA_MAX_IMAGE/VIDEO/DOC_MB` (8/25/10), `MEDIA_URL_EXPIRE_SECONDS`, `S3_*`, `REEL_*` (`REEL_MIN_DURATION` 15, `REEL_MAX_DURATION` 30, `REEL_RENDER_TIMEOUT` 300), `EDGE_TTS_VOICE`, `LLM_API_KEY/BASE_URL/MODEL`.

## Storage
- `services/storage.py`: ABC `StorageBackend` (`save_bytes`, `save_file`, `exists`, `delete`, `get_download_url`, `get_upload_url`, `resolve_local_path`). `get_storage_backend(provider=None)` elige por `STORAGE_BACKEND` o por el `storage_provider` **de la fila**, así que en una migración lo viejo se sigue sirviendo de local y lo nuevo de S3.
- `LocalFileStore`: raíz `MEDIA_DIR` resuelta; toda key pasa por `resolve().is_relative_to(base)` (anti path traversal → `ValueError`).
- `S3FileStore`: `boto3` con import perezoso y cliente cacheado (`create_s3_client`); presigned GET/PUT; `S3_PUBLIC_BASE_URL` solo para `visibility=public`.
- Keys: `plantel_{id|global}/{category}/{YYYY}/{MM}/{uuid}.{ext}`; el nombre del usuario nunca toca el disco.
- Imágenes: `optimize_image` (Pillow: solo JPEG/PNG/WebP de entrada, EXIF transpose, máx. 1440 px, WebP q78; quita EXIF/GPS). Video/PDF: firma mágica (`ftyp`, EBML, `%PDF-`) además del MIME declarado.
- Reels: `store_reel_video()` sube el mp4 del `TemporaryDirectory` al backend y crea su `media_assets` (`reel_video`, `entity_type=reel`). Los reels legacy (sin `media_asset_id`) siguen leyendo `file_path` como ruta.

## Despliegue
- `backend/Dockerfile`: python:3.12-slim + ffmpeg + fonts-dejavu, usuario no-root `app` (uid 1000), `/app/media` escribible, `uvicorn --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1}`.
- `docker-compose.yml` (dev): `postgres:16-alpine` (healthcheck `pg_isready`, volumen `postgres-data`) + backend hot reload + volumen `aula-media:/app/media`.
- `docker-compose.prod.yml`: exige `SECRET_KEY` y `POSTGRES_PASSWORD`; `POSTGRES_HOST/PORT` para Postgres externo; `STORAGE_BACKEND`/`S3_*` pasan del entorno.
- `db.normalize_database_url`: `postgres://`/`postgresql://` → `postgresql+psycopg://`. PG: `pool_pre_ping`, `pool_size=5`, `max_overflow=10`. SQLite archivo: `PRAGMA foreign_keys=ON`, `journal_mode=WAL`.
- Guía: `docs/DEPLOY-FOUNDATHYON.md`.
