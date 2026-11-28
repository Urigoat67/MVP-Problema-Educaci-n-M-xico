# PERMISSIONS — RBAC y multi-tenancy
Última actualización: 2026-11-28

Fuente única de verdad en código: `backend/app/permissions.py`. Ningún router hace `if rol == ...` a mano: usa estos helpers.
Ataques cubiertos por `backend/tests/test_permissions.py` (+ `test_excel_users.py`, `test_reels.py`, `test_school_registration.py`).

## Roles
| Rol | `plantel_id` | Alcance |
| --- | --- | --- |
| `admin` | `NULL` (global) | Todo, todos los planteles. Único que crea planteles, (des)activa planteles y crea/edita `admin`/`director`. |
| `director` | obligatorio | Solo su plantel. Gestiona `docente`/`alumno`, grupos, Excel e info de su plantel (no `activo`). Nunca toca `admin` ni otro `director` (ni a sí mismo vía `/users`). |
| `docente` | obligatorio | Solo los grupos donde `Grupo.docente_id == current.id` (y mismo plantel) y los alumnos inscritos en ellos. |
| `alumno` | obligatorio | Personal: `/auth/me`, `/auth/change-password`, sus grupos (solo lectura), reels de su plantel. |

Leyenda: ✅ todo · 🏫 solo su plantel · 👥 solo sus grupos/alumnos · 👤 solo lo propio · ❌ 403

## Matriz endpoint × rol
| Endpoint / acción | Admin | Director | Docente | Alumno | Regla de aislamiento (scope) |
| --- | --- | --- | --- | --- | --- |
| `POST /auth/login` · `register-school` · `register` | público | público | público | público | `register` jamás acepta `admin`/`director` (403); plantel `activo` + `allow_self_registration` |
| `GET /auth/me` · `POST /auth/change-password` | 👤 | 👤 | 👤 | 👤 | requiere `current_password` |
| `GET /planteles`, `GET /planteles/{id}` | ✅ | 🏫 | ❌ | ❌ | `ensure_same_plantel` |
| `POST /planteles` | ✅ | ❌ | ❌ | ❌ | clave/join_code únicos entre **ambos** campos (409) |
| `PATCH /planteles/{id}` | ✅ | 🏫 sin `activo` | ❌ | ❌ | `activo` solo admin (403) |
| `GET /users` | ✅ (`?plantel_id`) | 🏫 (ignora `plantel_id`) | 👥 él + alumnos de sus grupos | ❌ | `visible_users_filter` en el `WHERE` |
| `GET /users/{id}` | ✅ | 🏫 | 👥 él + alumnos de sus grupos | ❌ | `ensure_can_view_user` |
| `POST /users` | ✅ (no-admin exige `plantel_id`) | 🏫 solo `docente`/`alumno`; `plantel_id` forzado | ❌ | ❌ | `scope_plantel_id` + `ensure_can_assign_role` |
| `PATCH` / `DELETE /users/{id}` | ✅ (no a sí mismo: rol/desactivar) | 🏫 solo `docente`/`alumno` | ❌ | ❌ | `ensure_can_manage_user`; nuevo `rol` vía `ensure_can_assign_role` |
| `GET /users/excel-template` | ✅ | ✅ | ❌ | ❌ | — |
| `POST /users/import-excel` | ✅ (`?plantel_id` obligatorio) | 🏫 (`plantel_id` ignorado) | ❌ | ❌ | filas con `rol` ≠ `docente`/`alumno` → `ERROR` |
| `GET /users/export-excel` | ✅ (sin `plantel_id` = todos) | 🏫 | ❌ | ❌ | nunca contraseñas ni hashes |
| `POST /users/reset-passwords-excel` | ✅ | 🏫 solo `docente`/`alumno` | ❌ | ❌ | todo-o-nada: un objetivo ajeno/privilegiado → 403 sin cambios |
| `GET /grupos` | ✅ (`?plantel_id`) | 🏫 | 👥 donde es titular | 👤 donde está inscrito | `visible_groups_filter` |
| `GET /grupos/{id}` | ✅ | 🏫 | 👥 | 👤 | `ensure_can_view_group` |
| `POST /grupos` | ✅ | 🏫 (`docente_id` ∈ plantel) | 🏫 solo para sí (`docente_id` forzado a él) | ❌ | `get_plantel_member(..., DOCENTE)` → 400 |
| `PATCH /grupos/{id}` | ✅ | 🏫 (`docente_id` ∈ plantel) | 👥 solo `nombre`/`grado` | ❌ | docente con `docente_id`/`activo` → 403 |
| `POST`/`DELETE /grupos/{id}/alumnos/{alumno_id}` | ✅ | 🏫 | 👥 | ❌ | `ensure_can_manage_group` + alumno activo del **mismo plantel del grupo** (400) |
| `POST /reels` | ✅ | ✅ | ✅ | ✅ | `reel.user_id = current.id` |
| `GET /reels`, `/reels/{id}`, `/reels/{id}/video` | ✅ | 🏫 | 🏫 | 🏫 | autor ∈ plantel; ajeno → 404 (no revela existencia) |
| `GET /grupos/{id}/alumnos` | ✅ | 🏫 | 👥 | ❌ | `ensure_can_view_group` |
| `GET /catalog`, `/challenges*` | público | público | público | público | material didáctico, sin datos personales |
| `POST /evaluations*` | ✅ | ✅ | ✅ | ✅ | alumno: guarda resultado en su primer grupo activo **de su plantel** |
| `POST /results` | ✅ | 🏫 | 👥 | ❌ | `ensure_can_manage_group` + `get_plantel_member(ALUMNO)` + inscrito en el grupo (400) |
| `GET /results` | ✅ | 🏫 | 👥 | 👤 (forzado a sí mismo) | `ensure_can_view_user` / `ensure_can_view_group` |
| `GET /lessons` | ✅ | 🏫 | 👥 | 👤 (sus grupos; sin escuela → `[]`) | `visible_groups_filter` |
| `POST`/`DELETE /lessons` | ✅ | 🏫 | 👥 | ❌ | `ensure_can_manage_group` |
| `GET`/`POST /videos/challenge/{id}` | ✅ | ✅ | ✅ | ✅ (incluye sin escuela) | reto activo; generar = solo si no existe/está roto |
| `GET`/`POST /videos/{group\|lesson}/{id}` | ✅ | 🏫 | 👥 | 👤 inscrito | `ensure_can_view_group` del grupo (de la lección) |
| `POST /videos/...?regenerate=true` | ✅ | 🏫 | 👥 (sus grupos; retos: cualquier docente con plantel) | ❌ | `ensure_can_regenerate` |
| `GET /analytics/students/me*` | ❌ | ❌ | ❌ | 👤 | ranking: compañeros solo con iniciales |
| `GET /analytics/students/{id}` | ✅ | 🏫 | 👥 | ❌ | `ensure_can_view_user` |
| `GET /analytics/groups/{id}` | ✅ | 🏫 | 👥 | ❌ | `ensure_can_view_group` |
| `GET /analytics/teacher` | ❌ | ❌ | 👥 | ❌ | `visible_groups_filter` |
| `GET /analytics/school` | ✅ (`plantel_id` obligatorio) | 🏫 (ignora `plantel_id`) | ❌ | ❌ | `scope_plantel_id` |

| `POST /media/upload`, `/media/external-link`, `/media/presign-upload` | ✅ cualquier categoría (`plantel_id` opcional) | 🏫 `content_photo`, `student_note`, `submission_attachment` | 🏫 ídem director | 🏫 solo `student_note`, `submission_attachment`; `visibility` ≠ `public` | `ensure_can_upload_media`; `plantel_id` forzado a `tenant_id`; `owner_id = current.id` |
| `GET /media`, `/media/{id}/url`, `/media/{id}/file` | ✅ (`?plantel_id`) | 🏫 todo su plantel | 🏫 propios + `content_photo`/`reel_video` no privados + `student_note`/`submission_attachment` de **alumnos de sus grupos** | 👤 propios + 🏫 `content_photo`/`reel_video` con `visibility` `plantel`/`public` | `visible_media_filter` en el `WHERE` / `can_access_media`; ajeno → 403 "Fuera de tu plantel." |
| `DELETE /media/{id}` | ✅ | 🏫 | 👤 solo propios | 👤 solo propios | `can_access_media` + `ensure_can_delete_media` |

**Cuenta independiente** (`is_independent`: docente/alumno con `plantel_id NULL`, creada con `POST /auth/register-independent`): reels → 👤 solo propios (crear/listar/ver); media → 👤 solo propios, `visibility` forzada a `private`, categorías según su rol; usuarios, grupos y planteles → 403. Nadie de una escuela ve sus recursos ni viceversa.

**Reels de la clase** (`GET /reels/class/{group_id}`): admin ✅ · director 🏫 · docente 👥 solo grupos donde es titular (`ensure_can_view_group`) · alumno ❌.

**Banco de retos**: lectura → compartido (`plantel_id NULL`) para todos (incluso anónimo) + retos de la escuela solo para sus miembros (`visible_challenges_filter`; ajeno → 404). Crear: docente/director (a su plantel), admin (compartido); alumno ❌. Quitar: autor o director del plantel; compartido solo admin (`ensure_can_manage_challenge`).

**Media**: `reel_video` solo lo crea el sistema (o admin). `public` hoy equivale a `plantel` (reservado para acceso sin login a futuro). `/media/{id}/file?signature=` (JWT con claim `media=<id>`, 15 min, emitido por `/url` tras validar permiso) permite `<img>`/`<video src>` sin header; una firma no sirve para otro asset ni como Bearer.

**Reels configurable**: `REELS_REQUIRE_AUTH` (default `true` → 401 sin token). Con `false` (solo `docker-compose.yml` dev, porque `app/reels/page.tsx` no manda token y `<video src>` no puede mandar headers) el anónimo crea y ve **solo reels anónimos** (`user_id IS NULL`); nunca los de un plantel.

## Reglas obligatorias (anti-escalación y anti-IDOR)
1. **Tenant en el `WHERE`**: no-admin filtra por `plantel_id == current.plantel_id` (directo o vía FK: grupo→plantel, reel→autor→plantel). Listar con filtro, no filtrar en Python.
2. **Nunca confiar en `plantel_id` del cliente** (body/query) si no eres admin: `scope_plantel_id(current, requested)`.
3. **`None` no es un plantel**: no-admin con `plantel_id IS NULL` → 403 en todo (`tenant_id`).
4. **Toda referencia por ID se valida** (existe, rol esperado, activo, mismo plantel) en POST **y** PATCH: `get_plantel_member`. Mismo mensaje 400 si no existe o es de otro plantel.
5. **Escalación**: solo admin otorga `admin`/`director`; director solo gestiona `docente`/`alumno`; nadie cambia su propio `rol` ni se desactiva; docente no reasigna `docente_id`.
6. **Endpoints públicos** (`/auth/register*`) jamás aceptan `admin`/`director`; el director solo nace con su escuela (`register-school`).
7. **Credenciales**: bcrypt siempre (`hash_password`); contraseñas temporales (`secrets`) solo en memoria y en el `.xlsx` de respuesta; `must_change_password=True` cuando otra persona fija la contraseña.
8. **Excel de salida**: celdas que empiezan con `= + - @` se prefijan con `'` (inyección de fórmulas, `excel_users._safe`).
9. **Archivos/medios** se sirven solo tras validar permiso sobre el recurso dueño (patrón de reels).
10. **Mensajes**: 401 "No se pudo validar la credencial.", 403 "No tienes permisos para esta acción." / "Fuera de tu plantel." / "No puedes gestionar usuarios con ese rol.", 404 "<Recurso> no encontrado.". 404 en vez de 403 cuando revelar existencia filtra datos (reels).

## Checklist de seguridad para PRs (endpoints nuevos)
- [ ] ¿Usa `require_roles(...)` o `get_current_user`? ¿Qué pasa sin token (401) y con rol `alumno` (403)?
- [ ] ¿La consulta filtra por plantel en el `WHERE` (`visible_*_filter` / `scope_plantel_id`)?
- [ ] ¿Cada ID recibido (path/body) se valida contra el plantel del recurso (`get_plantel_member`, `ensure_*`)?
- [ ] ¿Se valida también en `PATCH`, campo por campo (`rol`, `plantel_id`, `docente_id`, `activo`)?
- [ ] ¿Ningún payload público acepta `rol` privilegiado?
- [ ] ¿La respuesta usa un schema `*Out` sin `password_hash`?
- [ ] ¿Unicidad (username/email/clave) da 409 y no 500? ¿Transacción atómica con `rollback`?
- [ ] Tests: feliz + 401 + 403 por rol + cross-tenant (plantel A sobre B) + escalación.
