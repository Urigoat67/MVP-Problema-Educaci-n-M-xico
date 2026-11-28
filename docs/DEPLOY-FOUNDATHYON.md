# Despliegue del backend en Foundathyon ($0 extra)
Última actualización: 2026-11-28

> Nota: las skills de Foundathyon (`platform`, `deployments`, `monitoring`) **no están instaladas**
> en este repo, así que esta guía no se validó contra su documentación oficial. Describe lo que
> necesita el contenedor. Ajusta los nombres de pantallas/comandos a lo que muestre Foundathyon.

## 1. Qué se despliega
- Imagen: `backend/Dockerfile` (python 3.12-slim + ffmpeg, usuario no-root `app`).
- Escucha en `${PORT:-8000}` y `--workers ${WEB_CONCURRENCY:-1}` (1 worker: poca RAM y los
  reels corren en `BackgroundTasks` dentro del proceso).
- Base de datos: PostgreSQL 16 (servicio de Foundathyon o contenedor `postgres:16-alpine`).
- Archivos: FileStore local en `/app/media` (`STORAGE_BACKEND=local`).

## 2. Variables de entorno
| Variable | Valor | Notas |
| --- | --- | --- |
| `DATABASE_URL` | `postgres://user:pass@host:5432/aula` | `postgres://` y `postgresql://` se convierten solos a `postgresql+psycopg://` |
| `SECRET_KEY` | aleatoria (`python -c "import secrets;print(secrets.token_urlsafe(48))"`) | obligatoria |
| `SEED_ADMIN_PASSWORD` | fuerte | el seed crea `admin` al arrancar |
| `CORS_ORIGINS` | `["https://<front>"]` | JSON |
| `STORAGE_BACKEND` | `local` | |
| `MEDIA_DIR` | `/app/media` | default de la imagen |
| `REELS_REQUIRE_AUTH` | `false` solo mientras `app/reels/page.tsx` no mande token | |
| `LLM_API_KEY` | opcional | sin ella, guion fallback |

## 2b. Servicio del frontend
- El navegador **no** llama al back directo: pide `/api/v1/*` al dominio del front y
  `app/api/v1/[...path]/route.ts` lo reenvía a `BACKEND_URL` (runtime, red interna). No hace falta CORS
  ni variables de build.
- Variable del front: `BACKEND_URL=http://<host-interno-del-back>:<puerto>` (o la URL https pública del back).
- **No** definas `NEXT_PUBLIC_API_URL` (si se define, el navegador llama directo y necesita CORS).
- Health check del front: `/` en el puerto 3000 (el front no tiene `/health`).

## 3. Disco efímero vs volumen persistente
- **Con volumen** montado en `/app/media`: fotos, apuntes y reels sobreviven reinicios. Es lo ideal.
- **Sin volumen** (disco efímero): todo funciona, pero los binarios se pierden al recrear el
  contenedor. Los apuntadores en Postgres quedan, y la API responde **404 limpio**
  ("Archivo no encontrado." / "El video ya no está disponible; vuelve a generarlo."), nunca 500.
- Los videos de YouTube/Drive se registran con `POST /api/v1/media/external-link` y ocupan 0 bytes.

**Para el pitch:** la demo corre en vivo sobre el FileStore local. Postgres guarda solo apuntadores
(`media_assets`) y nunca BYTEA. Para migrar a S3, R2, MinIO o B2 basta con
`STORAGE_BACKEND=s3` más las variables `S3_*`, sin tocar código, endpoints ni schema. Los assets
viejos siguen sirviéndose desde su proveedor original porque cada fila guarda su `storage_provider`.

## 4. Migrar a S3/R2 (cuando haya presupuesto)
```
STORAGE_BACKEND=s3
S3_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com   # vacío para AWS
S3_REGION=auto                                                   # us-east-1 en AWS
S3_BUCKET=aula-media
S3_ACCESS_KEY_ID=...
S3_SECRET_ACCESS_KEY=...
```
- Lo nuevo va al bucket. `GET /media/{id}/file` responde 307 a una presigned URL.
- `POST /media/presign-upload` habilita la subida directa navegador → bucket. Ojo: así la
  imagen no pasa por la optimización a WebP.
- Copiar lo viejo (opcional): `aws s3 sync /app/media s3://aula-media` y luego
  `UPDATE media_assets SET storage_provider='s3', bucket='aula-media' WHERE storage_provider='local';`

## 5. Monitoreo
| Endpoint | Uso | Respuesta |
| --- | --- | --- |
| `GET /health` | liveness (sin I/O) | `{"status":"ok"}` |
| `GET /ready` | readiness: `SELECT 1` + storage escribible/configurado | 200 `{"status":"ready","database":"ok","storage":"ok","storage_provider":"local"}` o **503** |

## 6. Checklist
1. Crear la base de datos Postgres 16 y copiar su URL a `DATABASE_URL`.
2. Build y push de la imagen `backend/` al registry (o conectar el repo al CI de la plataforma).
3. Configurar las variables de la sección 2 y montar el volumen en `/app/media` si existe.
4. Health check → `/health`; readiness → `/ready`.
5. Smoke: `curl https://<api>/ready`, login `admin`, `POST /api/v1/media/upload` con una foto.

## Local (equivalente)
```bash
SECRET_KEY=... POSTGRES_PASSWORD=... docker-compose -f docker-compose.prod.yml up -d --build
curl -s localhost:8000/ready
```
