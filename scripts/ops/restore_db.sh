#!/usr/bin/env bash
# Restore a backup into a TARGET database. Refuses to touch a non-empty database unless FORCE=1.
# Usage: DATABASE_URL_PG=postgresql://.../careeriq_restore ./restore_db.sh backups/careeriq_X.dump
set -euo pipefail
: "${DATABASE_URL_PG:?set DATABASE_URL_PG}"
dump="${1:?usage: restore_db.sh <dump file>}"
tables=$(psql "$DATABASE_URL_PG" -Atc "select count(*) from information_schema.tables where table_schema='public'")
if [ "$tables" != "0" ] && [ "${FORCE:-0}" != "1" ]; then
  echo "Target database already has $tables tables. Restore into an empty database, or set FORCE=1 to overwrite." >&2
  exit 1
fi
pg_restore --no-owner --clean --if-exists --dbname="$DATABASE_URL_PG" "$dump"
echo "restore ok. Now run: alembic upgrade head   (applies any migrations newer than the backup)"
