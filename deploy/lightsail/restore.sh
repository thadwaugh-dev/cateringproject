#!/bin/bash
# Restore one backup folder onto this server.
# Usage: sudo ./restore.sh /var/backups/cateringops/CateringOps-YYYY-MM-DD_HHMMSS
set -euo pipefail

SRC="${1:-}"
DB_NAME="${DB_NAME:-CateringOps}"
DATA_DIR="${DATA_DIR:-/var/lib/odoo}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi
if [[ -z "$SRC" || ! -f "$SRC/database.dump" || ! -f "$SRC/filestore.tar.gz" ]]; then
  echo "Pass a backup folder that contains database.dump and filestore.tar.gz."
  exit 1
fi

echo "Stopping Odoo."
if [[ -d /run/systemd/system ]]; then
  systemctl stop odoo || true
else
  service odoo stop || true
fi

echo "Recreating database ${DB_NAME}."
sudo -u postgres psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();" >/dev/null
sudo -u postgres dropdb --if-exists "$DB_NAME"
sudo -u postgres createdb -O odoo "$DB_NAME"
sudo -u postgres pg_restore --no-owner --role=odoo --dbname="$DB_NAME" < "$SRC/database.dump"

filestore="${DATA_DIR}/filestore/${DB_NAME}"
rm -rf "$filestore"
mkdir -p "$filestore"
tar -C "$filestore" -xzf "$SRC/filestore.tar.gz"
chown -R odoo:odoo "${DATA_DIR}/filestore"

if [[ -d /run/systemd/system ]]; then
  systemctl start odoo
else
  service odoo start
fi
echo "Restore finished. Log in and open a quotation you expect to see."
