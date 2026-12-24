#!/bin/bash
# Preview or apply Fayetteville clients, businesses, venues, and rep-clinic links.
# Default is preview. Pass --apply to write.
# Usage:
#   sudo bash load_fayetteville_clients.sh /path/to/folder
#   sudo bash load_fayetteville_clients.sh /path/to/folder --apply
set -euo pipefail

DB_NAME="${DB_NAME:-CateringOps}"
CONF="/etc/odoo/odoo.conf"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PY_SCRIPT="${SCRIPT_DIR}/load_fayetteville_clients.py"
LOG="/var/log/odoo/load-fayetteville-clients.log"
FOLDER=""
APPLY=0

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    *)
      if [[ -z "$FOLDER" ]]; then
        FOLDER="$1"
        shift
      else
        echo "Unknown argument."
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$FOLDER" || ! -d "$FOLDER" ]]; then
  echo "Pass the folder that holds the client CSV files."
  exit 1
fi
if [[ ! -f "$PY_SCRIPT" ]]; then
  echo "Loader script is missing."
  exit 1
fi

if ! python3 "$PY_SCRIPT" --validate "$FOLDER"; then
  echo "Client files were refused. Nothing was written."
  exit 1
fi

if [[ "$APPLY" -eq 1 ]]; then
  echo "Taking a backup before the Fayetteville client load."
  /usr/local/sbin/cateringops-backup
fi

echo "Running Fayetteville client loader."
if ! sudo -u odoo env \
  FAY_CLIENTS_FOLDER="$FOLDER" \
  FAY_CLIENTS_APPLY="$APPLY" \
  FAY_CLIENTS_FAIL="${FAY_CLIENTS_FAIL:-0}" \
  odoo shell -c "$CONF" -d "$DB_NAME" --workers=0 --stop-after-init --log-level=warn \
  < "$PY_SCRIPT" > "$LOG" 2>&1; then
  echo "Fayetteville client load failed. Last safe lines:"
  grep -E '^(Mode:|business_|client_|venue_|link_|rows |Apply |Preview |FAYETTEVILLE_|AMBIGUOUS |XMLID_|MISSING_|FORCED_|CARD_|DUPLICATE_|UNKNOWN_|VALIDATE_|RuntimeError: FORCED_FAILURE)' "$LOG" || true
  exit 1
fi
if grep -q '^Mode:' "$LOG"; then
  sed -n '/^Mode:/,$p' "$LOG"
else
  echo "Loader finished with no summary."
  exit 1
fi
