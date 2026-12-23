#!/bin/bash
# Restore a workbench dump copied to /tmp/cateringops-move/.
# Expects database.dump, filestore.tar.gz, and postgres_version.txt.
# The server PostgreSQL major version must be the same or newer than the dump.
set -euo pipefail

SRC="${1:-/tmp/cateringops-move}"
DB_NAME="${DB_NAME:-CateringOps}"
DATA_DIR="${DATA_DIR:-/var/lib/odoo}"
BASE_URL="${BASE_URL:-}"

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

if [[ -d /run/systemd/system ]]; then
  systemctl stop odoo || true
else
  service odoo stop || true
fi
sudo -u postgres psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();" >/dev/null || true
sudo -u postgres dropdb --if-exists "$DB_NAME"
sudo -u postgres createdb -O odoo "$DB_NAME"
if ! sudo -u postgres pg_restore --no-owner --role=odoo --dbname="$DB_NAME" < "$SRC/database.dump"; then
  echo "pg_restore reported errors. Read them before continuing. Role warnings can be normal with --no-owner."
fi

filestore="${DATA_DIR}/filestore/${DB_NAME}"
rm -rf "$filestore"
mkdir -p "$filestore"
tar -C "$filestore" -xzf "$SRC/filestore.tar.gz"
chown -R odoo:odoo "${DATA_DIR}/filestore"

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

echo "Counts after restore:"
sudo -u postgres psql -d "$DB_NAME" -c "SELECT 'partners' AS item, count(*) FROM res_partner UNION ALL SELECT 'venues', count(*) FROM catering_venue UNION ALL SELECT 'orders', count(*) FROM sale_order UNION ALL SELECT 'saved_cards', count(*) FROM catering_partner_card;"

if [[ -d /run/systemd/system ]]; then
  systemctl start odoo
else
  service odoo start
fi
echo "Import finished. Next run clear_test_cards.sh before any live charge."
echo "Cutover: after the checks in RUNBOOK.md pass, stop using the Windows copy for real orders."
