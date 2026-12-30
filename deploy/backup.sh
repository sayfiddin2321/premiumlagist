#!/usr/bin/env bash
# Kunlik zaxira: cron:  15 3 * * *  /srv/lms/app/deploy/backup.sh
set -euo pipefail
APP=/srv/lms/app; OUT=/srv/lms/backups; STAMP=$(date +%F); mkdir -p "$OUT"
set -a; source "$APP/.env"; set +a
if [ "${LMS_DB_ENGINE:-sqlite}" = "postgres" ]; then
  PGPASSWORD="$LMS_DB_PASSWORD" pg_dump -h "${LMS_DB_HOST:-127.0.0.1}" -p "${LMS_DB_PORT:-5432}" -U "${LMS_DB_USER:-lms}" "${LMS_DB_NAME:-lms}" | gzip > "$OUT/db-$STAMP.sql.gz"
else
  sqlite3 "$APP/db.sqlite3" ".backup '$OUT/db-$STAMP.sqlite3'" && gzip -f "$OUT/db-$STAMP.sqlite3"   # WAL bilan xavfsiz nusxa
fi
tar -czf "$OUT/media-$STAMP.tar.gz" -C "$APP" media
find "$OUT" -type f -mtime +14 -delete        # 14 kundan eskisini o'chirish
