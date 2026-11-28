#!/bin/sh
# Start script for hosts that run a single instance (e.g. Render free tier): migrate, then serve.
# With several instances, run `alembic upgrade head` as a separate one-off job instead.
set -e
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-1}" --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"
