#!/bin/sh
# One-off seed su Railway (shell del servizio o `railway ssh`).
# Non usare `python` generico: le dipendenze sono solo in /opt/venv.
set -e
cd /app
export PYTHONPATH="/app:/app/scripts${PYTHONPATH:+:$PYTHONPATH}"
exec /opt/venv/bin/python /app/scripts/seed_dev.py