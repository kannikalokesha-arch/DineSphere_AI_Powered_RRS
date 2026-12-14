#!/usr/bin/env bash
set -euo pipefail

# Safe online SQLite backup using sqlite3 .backup (handles WAL mode safely)
DB_PATH="${DATABASE_PATH:-/var/lib/dinesphere/restaurant.db}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/dinesphere}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP_FILE="${BACKUP_DIR}/restaurant-${TIMESTAMP}.db"

mkdir -p "${BACKUP_DIR}"
sqlite3 "${DB_PATH}" ".backup '${BACKUP_FILE}'"
sqlite3 "${BACKUP_FILE}" "PRAGMA integrity_check;" | grep -qx "ok"
chmod 600 "${BACKUP_FILE}"

# Prune backups older than RETENTION_DAYS
find "${BACKUP_DIR}" -name "restaurant-*.db" -type f -mtime +"${RETENTION_DAYS}" -delete

echo "Backup created and verified: ${BACKUP_FILE}"
