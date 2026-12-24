#!/bin/bash
# Fresh Ubuntu 24.04 LTS Lightsail setup for CateringOps.
# Safe to re-run. Does not print the master password, database password, or Stripe key.
#
#   sudo bash setup.sh --domain catering.example.com
#   sudo bash setup.sh --domain catering.test --internal-tls
#   sudo bash setup.sh --domain catering.test --internal-tls --skip-firewall
set -euo pipefail

DOMAIN=""
INTERNAL_TLS=0
SKIP_FIREWALL=0
BRANCH="${BRANCH:-cursor/customer-venue-crm-e690}"
REPO_URL="${REPO_URL:-https://github.com/thadwaugh-dev/cateringproject.git}"
REPO_DIR="/opt/cateringproject"
LOCAL_REPO=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --domain) DOMAIN="${2:-}"; shift 2 ;;
    --internal-tls) INTERNAL_TLS=1; shift ;;
    --skip-firewall) SKIP_FIREWALL=1; shift ;;
    --branch) BRANCH="${2:-}"; shift 2 ;;
    --repo) REPO_URL="${2:-}"; shift 2 ;;
    --local-repo) LOCAL_REPO="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1"; exit 1 ;;
  esac
done

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo."
  exit 1
fi
if [[ -z "$DOMAIN" ]]; then
  echo "Pass --domain with the site name. Example: --domain catering.example.com"
  exit 1
fi
if [[ ! "$DOMAIN" =~ ^[A-Za-z0-9.-]+$ ]]; then
  echo "Domain contains characters this script will not use."
  exit 1
fi

. /etc/os-release
if [[ "${ID}" != "ubuntu" || "${VERSION_ID}" != "24.04" ]]; then
  echo "This script is for Ubuntu 24.04 LTS. This machine is ${PRETTY_NAME}."
  exit 1
fi

have_systemd() {
  [[ -d /run/systemd/system ]]
}

start_service() {
  local svc="$1"
  if have_systemd; then
    systemctl enable --now "$svc"
    systemctl restart "$svc"
  else
    echo "systemd is not running. Starting ${svc} directly."
    if [[ "$svc" == "postgresql" ]]; then
      service postgresql start || pg_ctlcluster 16 main start
    else
      service "$svc" start
    fi
  fi
}

stop_odoo() {
  if have_systemd; then
    systemctl stop odoo || true
  else
    service odoo stop || true
  fi
}

disable_odoo() {
  if have_systemd; then
    systemctl disable odoo || true
  else
    update-rc.d odoo disable || true
  fi
}

enable_odoo() {
  if have_systemd; then
    systemctl enable odoo
  else
    update-rc.d odoo enable || true
  fi
}

db_exists() {
  sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='CateringOps'" | grep -q 1
}

catering_ops_installed() {
  db_exists || return 1
  local state
  state="$(sudo -u postgres psql -d CateringOps -tAc "SELECT state FROM ir_module_module WHERE name='catering_ops'" 2>/dev/null | tr -d '[:space:]')"
  [[ "$state" == "installed" ]]
}

drop_blank_cateringops() {
  if db_exists && ! catering_ops_installed; then
    echo "Removing a blank auto-created CateringOps database. The default admin login must not stay live."
    sudo -u postgres psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='CateringOps' AND pid <> pg_backend_pid();" >/dev/null || true
    sudo -u postgres dropdb --if-exists CateringOps
    rm -rf /var/lib/odoo/filestore/CateringOps
  fi
}

export DEBIAN_FRONTEND=noninteractive

echo "Setting timezone to America/Chicago."
timedatectl set-timezone America/Chicago || true

if ! swapon --show | grep -q '/swapfile'; then
  echo "Creating a 2 GB swap file."
  fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
fi
grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab

apt-get update
apt-get install -y postgresql postgresql-contrib caddy fail2ban unattended-upgrades \
  git curl ca-certificates gnupg ufw tar python3-passlib openssh-server \
  xfonts-75dpi xfonts-base fontconfig fonts-dejavu fonts-liberation

if [[ ! -f /usr/share/keyrings/odoo-archive-keyring.gpg ]]; then
  curl -fsSL https://nightly.odoo.com/odoo.key | gpg --dearmor -o /usr/share/keyrings/odoo-archive-keyring.gpg
fi
echo 'deb [signed-by=/usr/share/keyrings/odoo-archive-keyring.gpg] https://nightly.odoo.com/18.0/nightly/deb/ ./' \
  > /etc/apt/sources.list.d/odoo.list
apt-get update
apt-get install -y odoo
# The Odoo package starts the service itself and can auto-create a blank database.
stop_odoo
disable_odoo

WK_DEB="/tmp/wkhtmltox_0.12.6.1-3.jammy_amd64.deb"
if ! wkhtmltopdf --version 2>/dev/null | grep -q 'patched qt'; then
  echo "Installing wkhtmltopdf 0.12.6.1 with patched Qt. The Ubuntu package does not draw headers and footers correctly."
  curl -fsSL -o "$WK_DEB" \
    https://github.com/wkhtmltopdf/packaging/releases/download/0.12.6.1-3/wkhtmltox_0.12.6.1-3.jammy_amd64.deb
  apt-get install -y "$WK_DEB"
fi
wkhtmltopdf --version | grep -q 'patched qt'

start_service postgresql
drop_blank_cateringops

DB_PASS_FILE="/root/cateringops-db-password"
if [[ ! -f "$DB_PASS_FILE" ]]; then
  openssl rand -base64 24 | tr -d '/+=' | head -c 32 > "$DB_PASS_FILE"
  chmod 600 "$DB_PASS_FILE"
fi
DB_PASSWORD="$(cat "$DB_PASS_FILE")"
sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='odoo'" | grep -q 1 \
  || sudo -u postgres createuser --createdb --no-superuser --no-createrole odoo
sudo -u postgres psql -c "ALTER USER odoo WITH PASSWORD '${DB_PASSWORD}';" >/dev/null

if [[ -n "$LOCAL_REPO" ]]; then
  mkdir -p "$REPO_DIR"
  cp -a "$LOCAL_REPO"/. "$REPO_DIR"/
elif [[ ! -d "$REPO_DIR/.git" ]]; then
  git clone --branch "$BRANCH" "$REPO_URL" "$REPO_DIR"
else
  git -C "$REPO_DIR" fetch origin "$BRANCH"
  git -C "$REPO_DIR" checkout "$BRANCH"
  git -C "$REPO_DIR" pull --ff-only origin "$BRANCH"
fi

MASTER_FILE="/root/cateringops-master-password"
if [[ ! -f "$MASTER_FILE" ]]; then
  openssl rand -base64 24 | tr -d '/+=' | head -c 32 > "$MASTER_FILE"
  chmod 600 "$MASTER_FILE"
fi
MASTER_PLAIN="$(cat "$MASTER_FILE")"
MASTER_HASH="$(python3 -c "from passlib.context import CryptContext; import sys; print(CryptContext(schemes=['pbkdf2_sha512']).hash(sys.argv[1]))" "$MASTER_PLAIN")"

mkdir -p /var/log/odoo /var/lib/odoo
chown odoo:odoo /var/log/odoo /var/lib/odoo

CONF="/etc/odoo/odoo.conf"
STRIPE_LINE="catering_stripe_secret_key_fayetteville ="
if [[ -f "$CONF" ]] && grep -q '^catering_stripe_secret_key_fayetteville' "$CONF"; then
  STRIPE_LINE="$(grep '^catering_stripe_secret_key_fayetteville' "$CONF" | tail -n 1)"
fi
sed -e "s|__ADMIN_PASSWD_HASH__|${MASTER_HASH}|" \
    -e "s|__DB_PASSWORD__|${DB_PASSWORD}|" \
    "$REPO_DIR/deploy/lightsail/odoo.conf.template" > "$CONF"
if [[ "$STRIPE_LINE" != "catering_stripe_secret_key_fayetteville =" ]]; then
  # The key can contain characters sed treats specially. Write the saved line back with awk.
  awk -v line="$STRIPE_LINE" 'BEGIN{done=0} /^catering_stripe_secret_key_fayetteville/ && !done {print line; done=1; next} {print}' "$CONF" > "${CONF}.tmp"
  mv "${CONF}.tmp" "$CONF"
fi
chown root:odoo "$CONF"
chmod 640 "$CONF"

TLS_LINE=""
if [[ "$INTERNAL_TLS" -eq 1 ]]; then
  TLS_LINE="tls internal"
fi
sed -e "s/DOMAIN_PLACEHOLDER/${DOMAIN}/" -e "s/TLS_PLACEHOLDER/${TLS_LINE}/" \
  "$REPO_DIR/deploy/lightsail/Caddyfile.template" > /etc/caddy/Caddyfile
sed -i '/^[[:space:]]*$/d' /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile
if have_systemd; then
  systemctl enable caddy
  systemctl reload caddy || systemctl restart caddy
elif pgrep -x caddy >/dev/null; then
  caddy reload --config /etc/caddy/Caddyfile
else
  service caddy restart || caddy start --config /etc/caddy/Caddyfile
fi

install -m 755 "$REPO_DIR/deploy/lightsail/backup.sh" /usr/local/sbin/cateringops-backup
cat > /etc/systemd/system/cateringops-backup.service <<'EOF'
[Unit]
Description=CateringOps nightly backup
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/cateringops-backup
EOF
cat > /etc/systemd/system/cateringops-backup.timer <<'EOF'
[Unit]
Description=Run the CateringOps backup every night
[Timer]
OnCalendar=*-*-* 02:15:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
if have_systemd; then
  systemctl daemon-reload
  systemctl enable --now cateringops-backup.timer
else
  echo "systemd is not running. Backup timer unit was written but not started."
fi

cat > /etc/fail2ban/filter.d/odoo-login.conf <<'EOF'
[Definition]
failregex = Login failed for db:\S+ login:\S+ from <HOST>
            Login failed for db:.* from <HOST>
ignoreregex =
EOF
cat > /etc/fail2ban/jail.d/cateringops.conf <<'EOF'
[sshd]
enabled = true
maxretry = 5
findtime = 10m
bantime = 1h

[odoo-login]
enabled = true
filter = odoo-login
logpath = /var/log/odoo/odoo-server.log
maxretry = 8
findtime = 10m
bantime = 1h
port = http,https
EOF
if have_systemd; then
  systemctl enable --now fail2ban
  systemctl restart fail2ban
else
  echo "systemd is not running. fail2ban config was written but the service was not started."
fi

cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
if have_systemd; then
  systemctl enable --now unattended-upgrades
fi

# SSH stays key-only. Do this only when the ubuntu user already has a key,
# so a re-run cannot lock the machine.
if [[ -s /home/ubuntu/.ssh/authorized_keys ]]; then
  install -d /etc/ssh/sshd_config.d
  cat > /etc/ssh/sshd_config.d/cateringops.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
EOF
  if have_systemd; then
    systemctl reload ssh || systemctl reload sshd || true
  fi
else
  echo "No ubuntu authorized_keys file found. SSH password setting was left unchanged."
fi

if [[ "$SKIP_FIREWALL" -eq 1 ]]; then
  echo "The Ubuntu firewall was NOT turned on. --skip-firewall is for test machines only."
else
  # Allow SSH before the firewall is turned on, so this session is not locked out.
  ufw default deny incoming
  ufw default allow outgoing
  ufw allow 22/tcp
  ufw allow 80/tcp
  ufw allow 443/tcp
  if ! ufw --force enable; then
    if have_systemd; then
      echo "The Ubuntu firewall did not start. SSH was allowed first, but setup stopped."
      exit 1
    fi
    echo "ufw could not start in this environment. Lightsail firewall rules are still required on the real server."
  fi
fi

drop_blank_cateringops
if catering_ops_installed; then
  enable_odoo
  start_service odoo
  echo
  echo "Setup finished."
  echo "Site: https://${DOMAIN}"
  echo "Odoo is enabled and running because CateringOps already has catering_ops installed."
else
  stop_odoo
  disable_odoo
  echo
  echo "Setup finished."
  echo "Site: https://${DOMAIN}"
  echo "Odoo is off until the import. Do not start it on a blank database."
fi
echo "Master password is only in ${MASTER_FILE} on this server."
echo "Database password is only in ${DB_PASS_FILE} on this server."
echo "Stripe key line is still blank until Thad types it in ${CONF}."
echo "Odoo listens on 127.0.0.1 only. The database manager is blocked at the proxy."
