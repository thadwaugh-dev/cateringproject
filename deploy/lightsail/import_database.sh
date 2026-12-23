#!/bin/bash
# Restore a workbench dump copied to /tmp/cateringops-move/.
# Expects database.dump, filestore.tar.gz, and postgres_version.txt.
# The server PostgreSQL major version must be the same or newer than the dump.
# After a successful restore, catering_ops is upgraded before Odoo serves users.
set -euo pipefail

SRC="${1:-/tmp/cateringops-move}"
DB_NAME="${DB_NAME:-CateringOps}"
DATA_DIR="${DATA_DIR:-/var/lib/odoo}"
BASE_URL="${BASE_URL:-}"
CONF="/etc/odoo/odoo.conf"
LOG="/var/log/odoo/import-upgrade.log"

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

keep_odoo_stopped() {
  if [[ -d /run/systemd/system ]]; then
    systemctl stop odoo || true
  else
    service odoo stop || true
  fi
}

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi
if [[ ! -f "$SRC/database.dump" || ! -f "$SRC/filestore.tar.gz" ]]; then
  echo "Missing database.dump or filestore.tar.gz in $SRC"
  exit 1
fi
if [[ -z "$BASE_URL" ]]; then
  echo "Set BASE_URL to the https address, for example https://catering.example.com"
  exit 1
fi

server_major="$(sudo -u postgres psql -tAc 'SHOW server_version_num')"
server_major="${server_major:0:2}"
echo "Server PostgreSQL major version: ${server_major}"
if [[ -f "$SRC/postgres_version.txt" ]]; then
  dump_major="$(tr -d '[:space:]' < "$SRC/postgres_version.txt" | cut -d. -f1)"
  echo "Dump PostgreSQL major version: ${dump_major}"
  if [[ "$dump_major" -gt "$server_major" ]]; then
    echo "Refusing to restore. The dump is from PostgreSQL ${dump_major} and this server is ${server_major}."
    echo "A newer dump cannot be restored onto an older server."
    exit 1
  fi
  echo "Version check passed. PostgreSQL ${dump_major} can be restored onto PostgreSQL ${server_major}."
else
  echo "postgres_version.txt is missing. pg_restore will refuse a dump that is too new."
fi

stop_odoo

TMP_DB="${DB_NAME}_import"
filestore="${DATA_DIR}/filestore/${DB_NAME}"
filestore_incoming="${DATA_DIR}/filestore/${DB_NAME}.incoming"
filestore_previous="${DATA_DIR}/filestore/${DB_NAME}.previous"

drop_temp_restore() {
  sudo -u postgres psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${TMP_DB}' AND pid <> pg_backend_pid();" >/dev/null || true
  sudo -u postgres dropdb --if-exists "$TMP_DB"
  rm -rf "$filestore_incoming"
}

# Restore into a temporary database first. The live CateringOps database is
# replaced only after pg_restore and the filestore extract both succeed.
drop_temp_restore
sudo -u postgres createdb -O odoo "$TMP_DB"
# --no-owner skips restored ownership so a missing Windows role does not fail the restore.
if ! sudo -u postgres pg_restore --no-owner --role=odoo --dbname="$TMP_DB" < "$SRC/database.dump"; then
  drop_temp_restore
  keep_odoo_stopped
  echo "pg_restore failed. The import stopped. The existing ${DB_NAME} database and filestore were left in place. Odoo is left stopped."
  exit 1
fi

rm -rf "$filestore_incoming"
mkdir -p "$filestore_incoming"
if ! tar -C "$filestore_incoming" -xzf "$SRC/filestore.tar.gz"; then
  drop_temp_restore
  echo "Filestore extract failed. The import stopped. The existing ${DB_NAME} database and filestore were left in place. Odoo is left stopped."
  exit 1
fi
chown -R odoo:odoo "$filestore_incoming"
if [[ "$(stat -c '%U:%G' "$filestore_incoming")" != "odoo:odoo" ]]; then
  drop_temp_restore
  echo "Filestore is not owned by odoo. The existing ${DB_NAME} database and filestore were left in place. Odoo is left stopped."
  exit 1
fi
if find "$filestore_incoming" \( ! -user odoo -o ! -group odoo \) | grep -q .; then
  drop_temp_restore
  echo "A filestore file is not owned by odoo. The existing ${DB_NAME} database and filestore were left in place. Odoo is left stopped."
  exit 1
fi

OLD_DB="${DB_NAME}_previous"
sudo -u postgres psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('${DB_NAME}', '${TMP_DB}', '${OLD_DB}') AND pid <> pg_backend_pid();" >/dev/null || true
sudo -u postgres dropdb --if-exists "$OLD_DB"
if sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
  sudo -u postgres psql -c "ALTER DATABASE \"${DB_NAME}\" RENAME TO \"${OLD_DB}\";"
fi
if ! sudo -u postgres psql -c "ALTER DATABASE \"${TMP_DB}\" RENAME TO \"${DB_NAME}\";"; then
  if sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${OLD_DB}'" | grep -q 1; then
    sudo -u postgres psql -c "ALTER DATABASE \"${OLD_DB}\" RENAME TO \"${DB_NAME}\";" || true
  fi
  drop_temp_restore
  echo "Could not put the restored database in place. The previous ${DB_NAME} database was kept if it was still present. Odoo is left stopped."
  exit 1
fi
sudo -u postgres dropdb --if-exists "$OLD_DB"

rm -rf "$filestore_previous"
if [[ -d "$filestore" ]]; then
  mv "$filestore" "$filestore_previous"
fi
mv "$filestore_incoming" "$filestore"
rm -rf "$filestore_previous"
chown -R odoo:odoo "${DATA_DIR}/filestore"
if [[ "$(stat -c '%U:%G' "$filestore")" != "odoo:odoo" ]]; then
  echo "Filestore is not owned by odoo. Odoo is left stopped."
  exit 1
fi
if find "$filestore" \( ! -user odoo -o ! -group odoo \) | grep -q .; then
  echo "A filestore file is not owned by odoo. Odoo is left stopped."
  exit 1
fi

sudo -u postgres psql -d "$DB_NAME" -v url="$BASE_URL" <<'SQL'
INSERT INTO ir_config_parameter (key, value)
SELECT 'web.base.url', :'url'
WHERE NOT EXISTS (SELECT 1 FROM ir_config_parameter WHERE key = 'web.base.url');
UPDATE ir_config_parameter SET value = :'url' WHERE key = 'web.base.url';
INSERT INTO ir_config_parameter (key, value)
SELECT 'web.base.url.freeze', 'True'
WHERE NOT EXISTS (SELECT 1 FROM ir_config_parameter WHERE key = 'web.base.url.freeze');
UPDATE ir_config_parameter SET value = 'True' WHERE key = 'web.base.url.freeze';
SQL

got_url="$(sudo -u postgres psql -d "$DB_NAME" -tAc "SELECT value FROM ir_config_parameter WHERE key = 'web.base.url'")"
got_freeze="$(sudo -u postgres psql -d "$DB_NAME" -tAc "SELECT value FROM ir_config_parameter WHERE key = 'web.base.url.freeze'")"
got_url="$(echo "$got_url" | tr -d '[:space:]')"
got_freeze="$(echo "$got_freeze" | tr -d '[:space:]')"
if [[ "$got_url" != "$BASE_URL" ]]; then
  echo "web.base.url was not set to the requested address. Odoo is left stopped."
  exit 1
fi
if [[ "$got_freeze" != "True" ]]; then
  echo "web.base.url.freeze was not set. Odoo is left stopped."
  exit 1
fi
echo "web.base.url is set and frozen."
echo "Filestore is owned by odoo."

echo "Counts after restore:"
sudo -u postgres psql -d "$DB_NAME" -c "SELECT 'partners' AS item, count(*) FROM res_partner UNION ALL SELECT 'venues', count(*) FROM catering_venue UNION ALL SELECT 'orders', count(*) FROM sale_order UNION ALL SELECT 'saved_cards', count(*) FROM catering_partner_card;"

installed_version="$(sudo -u postgres psql -d "$DB_NAME" -tAc "SELECT latest_version FROM ir_module_module WHERE name = 'catering_ops'")"
installed_version="$(echo "$installed_version" | tr -d '[:space:]')"
echo "catering_ops version before upgrade: ${installed_version:-missing}"

# workers=0 keeps this a one-shot process. The service config uses workers=2,
# and that prefork mode does not exit on --stop-after-init.
if ! sudo -u odoo odoo -c "$CONF" -d "$DB_NAME" -u catering_ops --workers=0 --stop-after-init --logfile "$LOG"; then
  echo "catering_ops upgrade failed after the restore. Last lines of ${LOG}:"
  tail -30 "$LOG" || true
  keep_odoo_stopped
  echo "Odoo is left stopped."
  exit 1
fi

upgraded_version="$(sudo -u postgres psql -d "$DB_NAME" -tAc "SELECT latest_version FROM ir_module_module WHERE name = 'catering_ops' AND state = 'installed'")"
upgraded_version="$(echo "$upgraded_version" | tr -d '[:space:]')"
if [[ -z "$upgraded_version" ]]; then
  echo "catering_ops is not installed after the upgrade. Odoo is left stopped."
  exit 1
fi
echo "catering_ops version after upgrade: ${upgraded_version}"

start_odoo
echo "Import finished. Next run clear_test_cards.sh before any live charge."
echo "Cutover: after the checks in RUNBOOK.md pass, stop using the Windows copy for real orders."
