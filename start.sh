#!/usr/bin/env bash
# Single-container entrypoint: FastAPI (internal only) + Next.js (public port).
set -euo pipefail

# Load /app/.env if present. Variables already set by the platform win.
if [[ -f /app/.env ]]; then
  while IFS= read -r line || [[ -n $line ]]; do
    [[ $line =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
    key=${BASH_REMATCH[1]}
    value=${BASH_REMATCH[2]}
    [[ -z ${!key+x} ]] && export "$key=$value"
  done < /app/.env
fi

BACKEND_PORT=${BACKEND_PORT:-8765}
export BACKEND_URL=${BACKEND_URL:-http://127.0.0.1:${BACKEND_PORT}}
export MEDIA_DIR=${MEDIA_DIR:-/app/media}

cd /app/backend
uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" --workers "${WEB_CONCURRENCY:-1}" &

cd /app
node node_modules/next/dist/bin/next start -H 0.0.0.0 -p "${PORT:-3000}" &

# If either process dies, stop the container so the platform restarts it.
wait -n
exit $?
