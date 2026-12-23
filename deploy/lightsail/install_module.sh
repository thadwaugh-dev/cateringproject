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
    systemctl enable odoo
    systemctl start odoo
  else
    update-rc.d odoo enable || true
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
  stop_odoo
  echo "Odoo is left stopped so the default admin login is not served."
  exit 1
fi

ADMIN_FILE="/root/cateringops-admin-password"
if [[ ! -f "$ADMIN_FILE" ]]; then
  openssl rand -base64 24 | tr -d '/+=' | head -c 32 > "$ADMIN_FILE"
  chmod 600 "$ADMIN_FILE"
fi
ADMIN_PLAIN="$(cat "$ADMIN_FILE")"
ADMIN_HASH="$(python3 -c "from passlib.context import CryptContext; import sys; print(CryptContext(schemes=['pbkdf2_sha512']).hash(sys.argv[1]))" "$ADMIN_PLAIN")"
if ! sudo -u postgres psql -d "$DB_NAME" -v hash="$ADMIN_HASH" >/dev/null <<'SQL'
UPDATE res_users SET password = :'hash' WHERE login = 'admin';
SQL
then
  stop_odoo
  echo "Could not replace the default admin password. Odoo is left stopped."
  exit 1
fi
if sudo -u postgres psql -d "$DB_NAME" -tAc "SELECT password FROM res_users WHERE login='admin'" | grep -q .; then
  :
else
  stop_odoo
  echo "The admin password hash was not stored. Odoo is left stopped."
  exit 1
fi
start_odoo
echo "catering_ops installed on ${DB_NAME}. Log: ${LOG}"
echo "The default admin password was replaced. The new password is only in ${ADMIN_FILE} on this server."
