# syntax=docker/dockerfile:1

# --- Build stage ---
FROM python:3.11-slim-bookworm AS build
WORKDIR /src

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN python -m venv /opt/venv

# Install third-party deps from pyproject.toml only (code COPY below stays cache-friendly).
# Railway Metal builder: no bind mounts; cache mounts need id=s/<service-id>-<path> (see Railway docs).
COPY pyproject.toml ./
RUN python -c "import tomllib; from pathlib import Path; deps = tomllib.loads(Path('pyproject.toml').read_text())['project']['dependencies']; Path('/tmp/requirements.txt').write_text('\\n'.join(deps) + '\\n')" \
    && pip install --no-compile -r /tmp/requirements.txt

COPY alembic.ini main.py db.py ./
COPY admin ./admin
COPY auth ./auth
COPY config ./config
COPY core ./core
COPY notifications ./notifications
COPY services ./services
COPY web_share ./web_share
COPY static ./static
COPY alembic ./alembic
COPY scripts ./scripts

RUN pip install --no-compile --no-deps . \
    && chmod +x /src/scripts/docker-entrypoint.sh \
        /src/scripts/tab_python.sh \
        /src/scripts/seed-dev.sh \
        /src/scripts/railway-seed.sh

# --- Runtime stage ---
FROM python:3.11-slim-bookworm AS runtime
WORKDIR /app

RUN addgroup --system --gid 1001 appgroup \
    && adduser --system --uid 1001 --ingroup appgroup appuser \
    && mkdir -p /app/var/storage \
    && chown -R appuser:appgroup /app

COPY --from=build --chown=1001:1001 /opt/venv /opt/venv
COPY --from=build --chown=1001:1001 /src /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app:/app/scripts

USER appuser
EXPOSE 8000

ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
# No CMD: entrypoint starts uvicorn on $PORT (Railway sets PORT; default 8000 locally).