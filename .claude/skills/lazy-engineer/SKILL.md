---
name: lazy-engineer
description: Mentalidad de ingeniero flojo inteligente para el MVP/hackathon - máximo impacto con mínimo código, dependencias y complejidad operativa. Úsala antes de diseñar cualquier feature, al elegir librerías o cuando una solución empiece a crecer en archivos o capas.
---

# lazy-engineer

## Hereda y extiende, nunca reescribas
Antes de crear algo nuevo, revisa `backend/app/`:
- Schemas: hereda de `ORMModel` y de los `*Base` existentes (`UserBase`, `GrupoBase`, `PlantelBase`).
- Auth: reutiliza `get_current_user` y `require_roles(...)` de `deps.py`; si un chequeo de tenant se repite, extráelo **una vez** a `deps.py`.
- Modelos: copia el patrón de timestamps existente; si se repite en 3+ modelos nuevos, crea un mixin (`TimestampMixin`) y úsalo solo en lo nuevo.
- Trabajo pesado: `BackgroundTasks` (ya se usa en reels), no colas.

## Polimórfico > repetitivo
Si varios módulos adjuntan fotos/videos/archivos: **un** servicio de storage (`services/storage.py`, backend local hoy, S3/R2 mañana vía `boto3` tras la misma interfaz) y **una** tabla `media_assets` (`owner_type` + `owner_id`, `plantel_id`, `mime`, `size`, `path`). Nada de `fotos_tareas`, `videos_retos`, etc.

## Cero sobre-ingeniería
| En vez de | Usa |
| --- | --- |
| pandas | `openpyxl` |
| Celery / Redis / RQ | `BackgroundTasks` |
| langchain | `httpx` directo |
| ImageMagick / libs de imagen extra | `Pillow` |
| Repository/UnitOfWork | `Session` de SQLAlchemy en el router o un servicio simple |
| Alembic desde ya | `create_all` mientras sea SQLite/demo; Alembic solo al pasar a Postgres con datos reales |

## Regla 80/20 (hackathon)
Prioriza flujos completos end-to-end demostrables hoy (login → crear grupo → asignar alumnos → actividad → entrega) sobre arquitectura perfecta inconclusa. Que escale mañana sin reescribir, pero no lo construyas hoy.

## Checklist anti-bloat (antes de escribir código)
1. ¿Esto se usa ya / lo pidió alguien? Si no, no lo hagas.
2. ¿Puedo extender un archivo/clase existente en vez de crear 4 archivos nuevos?
3. ¿Puedo resolverlo con menos dependencias (idealmente cero nuevas)?
4. ¿Cuál es el diff más pequeño que pasa los tests y cumple el requisito?
