# Etapa de dependencias
FROM node:24-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# Etapa de desarrollo (hot reload con docker compose)
FROM node:24-alpine AS dev
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
EXPOSE 3000
CMD ["npm", "run", "dev"]

# Etapa de build
FROM node:24-alpine AS build
WORKDIR /app
# Empty = same-origin proxy (BACKEND_URL at runtime). Only set to call the API directly.
ARG NEXT_PUBLIC_API_URL=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# Etapa de producción
FROM node:24-alpine AS prod
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/.next ./.next
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/package.json ./package.json
COPY --from=build /app/next.config.ts ./next.config.ts
EXPOSE 3000
CMD ["npm", "run", "start"]

# ======================================================================
# Contenedor único (Foundathyon): FastAPI sirve API + front estático (next export).
# Es la última etapa, así que es la que se construye por defecto.
# ======================================================================
FROM node:24-slim AS web-build
WORKDIR /app
ARG NEXT_PUBLIC_API_URL=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN rm -rf backend && npm run build

FROM python:3.12-slim AS app
# Un solo proceso: uvicorn sirve la API y el front estático (out/). Sin Node en runtime.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    MEDIA_DIR=/app/media FRONTEND_DIR=/app/frontend \
    MALLOC_ARENA_MAX=2
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY --from=web-build /app/out frontend
COPY start.sh ./
# Opcional: si el .env viene en el contexto de build, start.sh lo carga.
COPY .env* ./
RUN rm -f .env.example \
    && useradd --uid 1000 --create-home app \
    && mkdir -p /app/media && chown -R app:app /app/media
USER app
EXPOSE 3000
CMD ["bash", "/app/start.sh"]
