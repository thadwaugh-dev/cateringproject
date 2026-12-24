#!/bin/bash
# Nightly CateringOps backup. Keeps 14 days. Does not print secrets.
set -euo pipefail

BACKUP_ROOT="${BACKUP_ROOT:-/var/backups/cateringops}"
KEEP_DAYS="${KEEP_DAYS:-14}"
DB_NAME="${DB_NAME:-CateringOps}"
DATA_DIR="${DATA_DIR:-/var/lib/odoo}"
LOG="${BACKUP_ROOT}/backup.log"

mkdir -p "$BACKUP_ROOT"

log() {
  printf '%s %s\n' "$(date -u +'%Y-%m-%dT%H:%M:%SZ')" "$*" | tee -a "$LOG"
}

fail() {
  log "FAILED: $*"
  exit 1
}

stamp="$(date -u +'%Y-%m-%d_%H%M%S')"
dest="${BACKUP_ROOT}/${DB_NAME}-${stamp}"
mkdir -p "$dest"

log "Backup started for ${DB_NAME}."
# postgres writes the dump to stdout. This script, running as root, writes the file.
if ! sudo -u postgres pg_dump --format=custom "$DB_NAME" > "${dest}/database.dump"; then
  rm -rf "$dest"
  fail "pg_dump failed"
fi
if [[ ! -s "${dest}/database.dump" ]]; then
  rm -rf "$dest"
  fail "database.dump is empty"
fi

filestore="${DATA_DIR}/filestore/${DB_NAME}"
if [[ ! -d "$filestore" ]]; then
  rm -rf "$dest"
  fail "filestore folder is missing"
fi
if ! tar -C "$filestore" -czf "${dest}/filestore.tar.gz" .; then
  rm -rf "$dest"
  fail "filestore archive failed"
fi
if [[ ! -s "${dest}/filestore.tar.gz" ]]; then
  rm -rf "$dest"
  fail "filestore archive is empty"
fi

find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -name "${DB_NAME}-*" -mtime +"$KEEP_DAYS" -print | while read -r old; do
  rm -rf "$old"
  log "Removed old backup $(basename "$old")"
done

if id ubuntu >/dev/null 2>&1; then
  chown -R root:ubuntu "$BACKUP_ROOT"
fi
chmod 750 "$BACKUP_ROOT" "$dest"
chmod 640 "${dest}/database.dump" "${dest}/filestore.tar.gz"
log "Backup finished: ${dest}"
