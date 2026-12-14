#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
OUT_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
install -d -m 0700 "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$OUT_DIR/dinesphere-$STAMP.sql.gz"
if ! docker compose exec -T db sh -ec 'pg_dump --no-owner --no-privileges -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip -9 > "$OUT"; then
  rm -f "$OUT"
  echo "Backup failed. Check database health. No partial dump was retained." >&2
  exit 1
fi
chmod 0600 "$OUT"
printf 'Created backup at %s. Copy it to an encrypted off-host location and test restore separately.\n' "$OUT"
