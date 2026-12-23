#!/bin/bash
# Pull catering_ops and upgrade the module. Takes a backup first.
# Usage: sudo /opt/cateringproject/deploy/lightsail/update.sh
set -euo pipefail

REPO="${REPO:-/opt/cateringproject}"
BRANCH="${BRANCH:-cursor/customer-venue-crm-e690}"
DB_NAME="${DB_NAME:-CateringOps}"
CONF="/etc/odoo/odoo.conf"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

echo "Taking a backup before the upgrade."
/usr/local/sbin/cateringops-backup

echo "Current commit: $(git -C "$REPO" rev-parse --short HEAD)"
git -C "$REPO" fetch origin "$BRANCH"
git -C "$REPO" checkout "$BRANCH"
git -C "$REPO" pull --ff-only origin "$BRANCH"
echo "New commit: $(git -C "$REPO" rev-parse --short HEAD)"

if [[ -d /run/systemd/system ]]; then
  systemctl stop odoo
else
  service odoo stop || true
fi
# workers=0 keeps this a one-shot process. The service config uses workers=2,
# and that prefork mode does not exit on --stop-after-init.
if ! sudo -u odoo odoo -c "$CONF" -d "$DB_NAME" -u catering_ops --workers=0 --stop-after-init; then
  if [[ -d /run/systemd/system ]]; then
    systemctl start odoo || true
  else
    service odoo start || true
  fi
  echo "Upgrade failed. See deploy/lightsail/RUNBOOK.md, section Rollback."
  exit 1
fi
if [[ -d /run/systemd/system ]]; then
  systemctl start odoo
  systemctl is-active --quiet odoo
else
  service odoo start
fi
echo "Upgrade finished. catering_ops is active."
