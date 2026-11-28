---
name: md-context-keeper
description: Mantiene la memoria viva del proyecto en docs/STATUS.md, docs/ARCHITECTURE.md y docs/PERMISSIONS.md. Úsala al iniciar una sesión (para cargar contexto sin re-escanear el repo) y al terminar cualquier feature, migración, cambio de endpoints o de permisos.
---

# md-context-keeper

Objetivo: no gastar contexto re-escaneando el repo. Los 3 docs son la fuente de verdad resumida.

## Documentos gestionados (exactamente estos 3)

| Archivo | Contenido |
| --- | --- |
| `docs/STATUS.md` | Estado del backend; checklist Hecho / En progreso / Pendiente; bugs y huecos de seguridad conocidos; **siguiente paso inmediato**. |
| `docs/ARCHITECTURE.md` | Diagrama ASCII; modelos y relaciones DB; contratos de endpoints activos; estrategia de storage y despliegue. |
| `docs/PERMISSIONS.md` | Matriz RBAC (roles × recursos × acciones); reglas de aislamiento multi-tenant por `plantel_id`. |

No crees otros docs de "memoria". Si algo no cabe en estos 3, probablemente no hace falta.

## Al iniciar sesión
1. Lee los 3 docs.
2. Solo abre código cuando el doc no baste o la tarea lo toque directamente.
3. Si detectas que un doc contradice el código, el código manda: corrige el doc.

## Al terminar una tarea
Actualiza **solo las secciones afectadas**:
- Feature/bugfix → `STATUS.md` (mover ítems de checklist, decisiones, siguiente paso).
- Modelo/migración/endpoint/storage/deploy nuevo → `ARCHITECTURE.md`.
- Cualquier cambio de quién-puede-qué o de filtros por plantel → `PERMISSIONS.md`.
- Cambia la línea `Última actualización: YYYY-MM-DD` del archivo tocado.

## Estilo
- Tablas y listas concretas; cero narrativa ni relleno.
- Rutas y nombres exactos (`backend/app/routers/users.py:121`, `Grupo.docente_id`).
- Cada archivo idealmente < 150 líneas. Si crece, poda lo obsoleto (lo hecho hace tiempo pasa a una línea).
- Decisiones: una línea con *qué* y *por qué*.
