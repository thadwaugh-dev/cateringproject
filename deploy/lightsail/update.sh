#!/bin/bash
# Pull catering_ops and upgrade the module. Takes a backup first.
# If the upgrade fails, restore that backup and the previous code.
# Usage: sudo /opt/cateringproject/deploy/lightsail/update.sh
set -euo pipefail

REPO="${REPO:-/opt/cateringproject}"
BRANCH="${BRANCH:-cursor/customer-venue-crm-e690}"
DB_NAME="${DB_NAME:-CateringOps}"
CONF="/etc/odoo/odoo.conf"
BACKUP_ROOT="${BACKUP_ROOT:-/var/backups/cateringops}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

start_odoo() {
  if [[ -d /run/systemd/system ]]; then
    systemctl enable odoo
    systemctl start odoo
  else
    update-rc.d odoo enable || true
    service odoo start
  fi
}

catering_ops_installed() {
  local state
  state="$(sudo -u postgres psql -d "$DB_NAME" -tAc "SELECT state FROM ir_module_module WHERE name='catering_ops'" 2>/dev/null | tr -d '[:space:]')"
  [[ "$state" == "installed" ]]
}

stop_odoo() {
  if [[ -d /run/systemd/system ]]; then
    systemctl stop odoo
  else
    service odoo stop || true
  fi
}

if ! catering_ops_installed; then
  stop_odoo
  echo "catering_ops is not installed on ${DB_NAME}. Update stopped. Odoo is left stopped."
  exit 1
fi

echo "Taking a backup before the upgrade."
/usr/local/sbin/cateringops-backup
BACKUP="$(ls -1dt "${BACKUP_ROOT}/${DB_NAME}-"* | head -n 1)"
if [[ -z "$BACKUP" || ! -f "$BACKUP/database.dump" || ! -f "$BACKUP/filestore.tar.gz" ]]; then
  echo "Backup folder was not found after the backup. Update stopped."
  exit 1
fi
echo "Backup folder: ${BACKUP}"

PREV="$(git -C "$REPO" rev-parse HEAD)"
echo "Current commit: $(git -C "$REPO" rev-parse --short HEAD)"
if ! git -C "$REPO" fetch origin "$BRANCH" \
  || ! git -C "$REPO" checkout "$BRANCH" \
  || ! git -C "$REPO" pull --ff-only origin "$BRANCH"; then
  git -C "$REPO" reset --hard "$PREV" || true
  echo "Could not pull ${BRANCH}. Code was left at the previous commit. Odoo was not upgraded."
  if catering_ops_installed; then
    start_odoo || true
  else
    stop_odoo
  fi
  exit 1
fi
echo "New commit: $(git -C "$REPO" rev-parse --short HEAD)"

stop_odoo
# workers=0 keeps this a one-shot process. The service config uses workers=2,
# and that prefork mode does not exit on --stop-after-init.
if ! sudo -u odoo odoo -c "$CONF" -d "$DB_NAME" -u catering_ops --workers=0 --stop-after-init; then
  echo "Upgrade failed. Rolling back code and database."
  git -C "$REPO" reset --hard "$PREV"
  if ! bash "$REPO/deploy/lightsail/restore.sh" "$BACKUP"; then
    echo "Rollback restore failed. See deploy/lightsail/RUNBOOK.md, section Rollback."
    exit 1
  fi
  echo "Rollback finished. Odoo is back on the previous code and database."
  exit 1
fi
start_odoo
if [[ -d /run/systemd/system ]]; then
  systemctl is-active --quiet odoo
fi
echo "Upgrade finished. catering_ops is active."
