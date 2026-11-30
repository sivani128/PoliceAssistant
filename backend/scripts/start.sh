#!/bin/sh
# Container entrypoint: migrate, create demo users (demo mode only, idempotent), start the API.
set -e
alembic upgrade head
python -m scripts.seed
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
