#!/bin/sh
# Seed utenti + catalogo. Usa sempre il Python del progetto.
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ -d "$ROOT" ]; then
  export PYTHONPATH="$ROOT:$ROOT/scripts${PYTHONPATH:+:$PYTHONPATH}"
fi
exec "$ROOT/scripts/tab_python.sh" "$ROOT/scripts/seed_dev.py" "$@"