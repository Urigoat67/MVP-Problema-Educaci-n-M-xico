#!/usr/bin/env bash
# Single-container entrypoint: one uvicorn process serves the API and the static front.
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

export MEDIA_DIR=${MEDIA_DIR:-/app/media}
export FRONTEND_DIR=${FRONTEND_DIR:-/app/frontend}

cd /app/backend
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-3000}" --workers "${WEB_CONCURRENCY:-1}" \
  --proxy-headers --forwarded-allow-ips='*'
