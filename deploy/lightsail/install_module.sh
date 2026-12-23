#!/bin/bash
# Install catering_ops on CateringOps with no demo data.
# Stops Odoo first so the install is not blocked by the running service.
# Usage: sudo bash install_module.sh
set -euo pipefail

DB_NAME="${DB_NAME:-CateringOps}"
CONF="/etc/odoo/odoo.conf"
LOG="/var/log/odoo/install-catering-ops.log"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

stop_odoo() {
  if [[ -d /run/systemd/system ]]; then
    systemctl stop odoo || true
  else
    service odoo stop || true
  fi
}

start_odoo() {
  if [[ -d /run/systemd/system ]]; then
    systemctl start odoo
  else
    service odoo start
  fi
}

stop_odoo
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
  sudo -u postgres createdb -O odoo "$DB_NAME"
fi

# --without-demo with no module list disables demo data for every module.
# workers=0 keeps this a one-shot process. The service config uses workers=2,
# and that prefork mode does not exit on --stop-after-init.
if ! sudo -u odoo odoo -c "$CONF" -d "$DB_NAME" -i catering_ops --without-demo --workers=0 --stop-after-init --logfile "$LOG"; then
  echo "Install failed. Last lines of ${LOG}:"
  tail -30 "$LOG"
  start_odoo
  exit 1
fi
start_odoo
echo "catering_ops installed on ${DB_NAME}. Log: ${LOG}"
