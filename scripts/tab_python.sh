#!/bin/sh
# Interpreter con le dipendenze di tab-be (Docker / venv locale).
set -e
if [ -x /opt/venv/bin/python ]; then
  exec /opt/venv/bin/python "$@"
fi
if [ -x /app/.venv/bin/python ]; then
  exec /app/.venv/bin/python "$@"
fi
if [ -x ".venv/bin/python" ]; then
  exec ".venv/bin/python" "$@"
fi
if command -v python3 >/dev/null 2>&1; then
  exec python3 "$@"
fi
exec python "$@"