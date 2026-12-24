#!/bin/bash
# Preview or apply Fayetteville company details, sales tax, and products.
# Default is preview. Pass --apply to write. Pass --force-prices to overwrite
# a price that was changed after the first load.
# Usage:
#   sudo bash load_fayetteville.sh
#   sudo bash load_fayetteville.sh --apply
#   sudo bash load_fayetteville.sh --apply --force-prices
set -euo pipefail

DB_NAME="${DB_NAME:-CateringOps}"
CONF="/etc/odoo/odoo.conf"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PY_SCRIPT="${SCRIPT_DIR}/load_fayetteville.py"
CSV_PATH="${FAY_CSV:-${SCRIPT_DIR}/fayetteville_products.csv}"
LOG="/var/log/odoo/load-fayetteville.log"
APPLY=0
FORCE_PRICES=0

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --force-prices) FORCE_PRICES=1; shift ;;
    *) echo "Unknown argument: $1"; exit 1 ;;
  esac
done

if [[ ! -f "$PY_SCRIPT" || ! -f "$CSV_PATH" ]]; then
  echo "Loader script or CSV is missing."
  exit 1
fi

echo "Taking a backup before the Fayetteville load."
/usr/local/sbin/cateringops-backup

echo "Running Fayetteville loader."
if ! sudo -u odoo env \
  FAY_APPLY="$APPLY" \
  FAY_FORCE_PRICES="$FORCE_PRICES" \
  FAY_CSV="$CSV_PATH" \
  odoo shell -c "$CONF" -d "$DB_NAME" --workers=0 --stop-after-init \
  < "$PY_SCRIPT" > "$LOG" 2>&1; then
  echo "Fayetteville load failed. Last lines of ${LOG}:"
  tail -30 "$LOG"
  exit 1
fi
# The shell log includes Odoo startup lines. Print the loader output.
if grep -q '^Mode:' "$LOG"; then
  sed -n '/^Mode:/,$p' "$LOG"
else
  cat "$LOG"
fi
echo "Full log: ${LOG}"
