#!/usr/bin/env bash
# Logical backup of the CareerIQ database (pg_dump custom format, compressed) with retention.
# Usage: DATABASE_URL_PG=postgresql://user:pass@host:5432/careeriq BACKUP_DIR=/backups RETAIN_DAYS=14 ./backup_db.sh
# (pg_dump needs a plain libpq URL: use postgresql://, not postgresql+psycopg://)
set -euo pipefail
: "${DATABASE_URL_PG:?set DATABASE_URL_PG (postgresql://...)}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETAIN_DAYS="${RETAIN_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/careeriq_$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --format=custom --no-owner --dbname="$DATABASE_URL_PG" --file="$out.partial"
mv "$out.partial" "$out"
# Verify the archive is readable before trusting it
pg_restore --list "$out" >/dev/null
echo "backup ok: $out ($(du -h "$out" | cut -f1))"
find "$BACKUP_DIR" -name 'careeriq_*.dump' -mtime +"$RETAIN_DAYS" -delete
# Resume files live in the `resumes` volume (/app/data/resumes) and need their own backup, e.g. tar + upload.
