---
name: backend-db-architect
description: Diseño e implementación de backend y base de datos nivel senior con FastAPI, SQLAlchemy 2.0, PostgreSQL/SQLite y seguridad OWASP (multi-tenant sin IDOR, RBAC, credenciales). Úsala al crear o modificar modelos, endpoints, schemas, dependencias de auth o tests del backend.
---

# backend-db-architect

Contexto: `backend/app/` (models.py, schemas.py, deps.py, security.py, routers/, services/). Lee `docs/ARCHITECTURE.md` y `docs/PERMISSIONS.md` antes de diseñar.

## Diseño relacional
- SQLAlchemy 2.0: `Mapped[...]` + `mapped_column(...)`; relaciones con `relationship(back_populates=...)`.
- Índice en toda FK (`index=True`): `plantel_id`, `owner_id`, `grupo_id`, `docente_id`, `user_id`…
- `UniqueConstraint` compuesto cuando la unicidad es por tenant (ej. `("plantel_id", "nombre")`).
- `ondelete="CASCADE"` o `"SET NULL"` explícito en cada FK nueva (y `nullable` coherente con SET NULL).
- Timestamps `created_at`/`updated_at` con `server_default=func.now()` como los modelos actuales.
- Operaciones compuestas en una transacción: `try: ... db.commit() except: db.rollback(); raise`. Usa `db.flush()` para obtener IDs antes del commit.
- **No renombres** tablas/columnas existentes (en español). Lo nuevo va en inglés.

## Multi-tenancy y seguridad (cero IDOR)
- Usuario no-`admin`: TODA consulta filtra en el `WHERE` por `plantel_id == current_user.plantel_id` (o por la cadena de FKs hasta el plantel).
- Nunca confíes en `plantel_id` del body/query si el usuario no es `admin`: sobrescríbelo con el del usuario.
- Al vincular entidades por ID (docente a grupo, alumno a grupo, asset a recurso) valida que **la entidad referenciada pertenezca al mismo plantel** y tenga el rol esperado.
- Valida también en `PATCH`, no solo en `POST` (campos como `docente_id`, `rol`, `plantel_id`, `activo`).
- Un `director` nunca modifica/desactiva a `admin` ni a otro `director`; nadie se auto-escala de rol.
- Un usuario no-admin con `plantel_id is None` no debe pasar ningún chequeo de tenant (`None == None` NO es "mismo plantel").
- Endpoints públicos de registro (si existen) jamás aceptan `rol=admin|director`.
- Prefiere 404 a 403 cuando revelar existencia cross-tenant filtra información (sé consistente con lo existente: hoy se usa 403 "Fuera de tu plantel.").
- Archivos: nombres generados por servidor (no del cliente), validar MIME/extensión/tamaño, servir solo tras chequeo de permisos.

## Credenciales
- Contraseñas: siempre `app.security.hash_password` (bcrypt). Nunca texto plano en DB, logs, ni respuestas (salvo export inicial).
- Export Excel de credenciales iniciales: contraseñas temporales generadas con `secrets`, viven solo en memoria mientras se arma el archivo (`BytesIO` + `openpyxl`); en DB solo el hash.
- `SECRET_KEY` y passwords de seed vienen de env; nunca hardcodear valores reales.

## Portabilidad SQLite (tests) ↔ PostgreSQL 16 (prod)
- Solo SQLAlchemy Core/ORM; nada de SQL raw específico de un motor si el ORM lo resuelve.
- Evita tipos exclusivos (`JSONB`, `ARRAY`) salvo con `with_variant`; usa `JSON`, `String(n)` con longitud.
- Ojo con case-sensitivity y `DateTime(timezone=True)` (SQLite no guarda tz).

## Testing obligatorio (`backend/tests/`)
Por cada endpoint/regla nueva:
- Caso feliz.
- Validación: 400 / 404 / 409 / 422.
- Seguridad: 401 sin token, 403 por rol, **cross-tenant** (usuario del plantel A sobre recurso del plantel B) y **escalación de privilegios**.
- Usa el fixture `client` de `tests/conftest.py` (SQLite en memoria, admin `admin`/`admin123`) y helpers `tests/utils.py` (`login`, `auth_headers`).
- Corre `cd backend && .venv/bin/pytest -q` y deja 100% verde.

## Código limpio
PEP 8, nombres en inglés para lo nuevo, funciones pequeñas, helpers de autorización reutilizables en `deps.py` en vez de copiar `if` en cada router, sin código muerto ni comentarios obvios.
