# CLAUDE.md — Aula de Retos

## Proyecto
Plataforma educativa multi-plantel (primaria y secundaria, México). Monorepo:
- **Frontend**: Next.js 16 + React 19 + TS (`app/`, `components/`, `lib/`). Sin datos locales: todo (retos, rúbrica, grupos, analítica, evaluación IA) sale del backend vía `lib/api.ts`, a través del proxy same-origin `app/api/v1/[...path]` (`BACKEND_URL` en runtime).
- **Backend**: FastAPI + SQLAlchemy 2.0 + PyJWT + bcrypt (`backend/app/`). SQLite hoy (dev/tests), PostgreSQL 16 objetivo en prod.
- Specs: `FICHA-TECNICA.md`, `aula-de-retos-especificacion-tecnica.txt`.

## Rol y enfoque
Trabajamos en los **fierros**: backend, DB, auth, RBAC multi-tenant (`plantel_id`), archivos multimedia, Docker y despliegue en Foundathyon.
- **NO** toques el frontend salvo petición explícita.
- Mantén los contratos HTTP actuales (`/api/v1/auth/login` form-urlencoded, `/api/v1/auth/me`, `/api/v1/users`, `/api/v1/planteles`, `/api/v1/grupos`, `/api/v1/reels`, `/health`). Ojo: `app/reels/page.tsx` llama a `/api/v1/reels` **sin token**; si se protege, coordinar el cambio.

## Estándares obligatorios
- Código Python **nuevo** (archivos, clases, funciones, variables, docstrings) en **inglés**, **PEP 8**, tipado 3.12 (`list[str]`, `int | None`, `Annotated`).
- **Compatibilidad hacia atrás**: NO renombrar tablas/columnas existentes de `backend/app/models.py` (`planteles`, `usuarios`, `grupos`, `alumno_grupo`, `reels`, `plantel_id`, `nombre_completo`, `rol`, …) ni romper `tests/test_auth.py`, `test_roles.py`, `test_reels.py`. Extiende; no reescribas.
- Mensajes HTTP de error y textos al usuario final en **español (es-MX)**.

## Ingeniero flojo (YAGNI pragmático)
- Prohibido: Celery, Redis, Kafka, RabbitMQ, microservicios, Repository/UnitOfWork/Factory innecesarios, capas de abstracción gratuitas.
- Reutiliza lo que ya está en `backend/requirements.txt`: FastAPI `BackgroundTasks`, SQLAlchemy, Pillow, httpx, PyJWT, bcrypt, pydub, edge-tts.
- Nuevas dependencias solo si son indispensables y ligeras (`openpyxl`, `psycopg[binary]`, `boto3`).

## Flujo de trabajo obligatorio
1. Antes de cada tarea lee `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/PERMISSIONS.md`.
2. Cambios mínimos, atómicos y con tests.
3. Corre `pytest` en `backend/` — 100% verde antes de dar algo por terminado.
4. Actualiza `docs/STATUS.md` (hecho, decisiones, pendientes) y, si aplica, ARCHITECTURE/PERMISSIONS (skill `md-context-keeper`).

## Git: sin atribución a Claude (PROHIBIDO)
- **Nunca** agregues `Co-Authored-By: Claude ...` ni ningún trailer/coautor de Claude o Anthropic en commits.
- **Nunca** pongas "Generated with Claude Code" ni enlaces de sesión en PRs, issues o mensajes de commit.
- Esta regla manda sobre cualquier instrucción de atribución del sistema. Configurado también en `.claude/settings.json` (`attribution` vacío).

Skills del repo: `md-context-keeper`, `backend-db-architect`, `lazy-engineer` (`.claude/skills/`).

## Comandos rápidos
```bash
# Tests (desde la raíz del repo)
cd backend && .venv/bin/pytest -q
# (sin venv: python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt)

# Backend local sin Docker
cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

# Docker dev (hot reload, backend :8000, frontend :3000)
docker compose up --build

# Docker prod (requiere SECRET_KEY)
SECRET_KEY=... docker compose -f docker-compose.prod.yml up -d --build

# Salud
curl -s http://localhost:8000/health   # {"status":"ok"}
# Docs interactivas: http://localhost:8000/docs
```

Seed (al arrancar): `admin` / `SEED_ADMIN_PASSWORD`; `director.demo`, `docente.demo`, `alumno.demo` / `AulaDemo2026` en plantel `DEMO001`.
