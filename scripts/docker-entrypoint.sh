#!/bin/sh
set -e
cd /app
# `db.py` lives at the repo root and is not an installed package.
# `python scripts/...` would otherwise put only `scripts/` on sys.path.
export PYTHONPATH="/app:/app/scripts${PYTHONPATH:+:$PYTHONPATH}"

# Compose sets DOCKER_* so a host .env.local (localhost) still works inside the network.
if [ -n "${DOCKER_DB_HOST:-}" ]; then
  export DB_HOST="$DOCKER_DB_HOST"
  export DB_PORT="${DOCKER_DB_PORT:-5432}"
  unset DATABASE_URL
  unset DATABASE_URL_ASYNC
fi
if [ -n "${DOCKER_REDIS_HOST:-}" ]; then
  export REDIS_URL="redis://${DOCKER_REDIS_HOST}:6379/0"
fi

TAB_PYTHON=/opt/venv/bin/python
if [ ! -x "$TAB_PYTHON" ]; then
  TAB_PYTHON=python
fi

"$TAB_PYTHON" /app/scripts/bootstrap_db.py
if [ "${SEED_AUTO_RUN:-false}" = "true" ]; then
  "$TAB_PYTHON" /app/scripts/seed_dev.py
fi

# Railway (and similar) inject PORT; never hardcode 8000 when args come from image CMD.
_listen_port="${PORT:-8000}"
if [ $# -eq 0 ]; then
  exec uvicorn main:app --host 0.0.0.0 --port "$_listen_port"
fi
if [ "$1" = "uvicorn" ]; then
  exec uvicorn main:app --host 0.0.0.0 --port "$_listen_port"
fi
exec "$@"
