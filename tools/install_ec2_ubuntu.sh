#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo: sudo bash tools/install_ec2_ubuntu.sh" >&2
  exit 1
fi

SOURCE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_ROOT=/opt/omes
DATA_DIR="${OMES_INSTALL_DATA_DIR:-/var/lib/omes}"
ESTATE_ROOT="${OMES_INSTALL_ESTATE_ROOT:-/mnt/omes-company}"

if [[ ! -f /etc/os-release ]] || ! . /etc/os-release || [[ "${ID:-}" != ubuntu ]]; then
  echo "This installer supports Ubuntu Server only. Use Ubuntu 24.04 LTS on EC2." >&2
  exit 1
fi
if [[ ! -f "$SOURCE_ROOT/app/review/api.py" || ! -f "$SOURCE_ROOT/app/discovery/jetdb_metadata.py" ]]; then
  echo "Run this script from the extracted OMES project; required app files are missing." >&2
  exit 1
fi
if [[ "$DATA_DIR" != /* || "$ESTATE_ROOT" != /* || "$ESTATE_ROOT" == *:* || "$DATA_DIR$ESTATE_ROOT" =~ [\ \&\|\\] ]]; then
  echo "Paths must be absolute; avoid spaces, '&', '|', backslashes, and ':' in the estate path." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  ca-certificates curl openjdk-17-jre-headless python3 python3-venv python3-dev \
  build-essential rsync

if ! getent group omes >/dev/null; then
  groupadd --system omes
fi
if ! id omes >/dev/null 2>&1; then
  useradd --system --gid omes --home-dir "$DATA_DIR" --no-create-home --shell /usr/sbin/nologin omes
fi

install -d -o root -g root -m 0755 "$APP_ROOT"
rsync -a \
  --exclude '/.git/' \
  --exclude '/.env' \
  --exclude '/.env.*' \
  --exclude '*.pem' \
  --exclude '*.key' \
  --exclude '/company-license.json' \
  --exclude '/runtime/' \
  --exclude '/app/output/' \
  --exclude '/app/sample_estate/' \
  --exclude '/app/vba_exports/' \
  --exclude '/tests/' \
  "$SOURCE_ROOT/" "$APP_ROOT/"
chown -R root:root "$APP_ROOT"
find "$APP_ROOT" -type d -exec chmod 0755 {} +
find "$APP_ROOT" -type f -exec chmod 0644 {} +

install -d -o omes -g omes -m 0750 "$DATA_DIR" "$DATA_DIR/databases" "$DATA_DIR/tools" "$DATA_DIR/vba_exports"
if ! mountpoint -q "$DATA_DIR"; then
  echo "Mount the dedicated EBS data volume at $DATA_DIR before installing OMES." >&2
  exit 1
fi
if [[ ! -d "$ESTATE_ROOT" ]] || ! runuser -u omes -- test -r "$ESTATE_ROOT" -a -x "$ESTATE_ROOT"; then
  echo "Mount the company source at $ESTATE_ROOT and grant the omes user read/traverse permission." >&2
  exit 1
fi
python3 -m venv "$APP_ROOT/.venv"
"$APP_ROOT/.venv/bin/python" -m pip install --upgrade pip
"$APP_ROOT/.venv/bin/pip" install -r "$APP_ROOT/requirements-ec2.txt"

if [[ ! -f /etc/omes/omes.env ]]; then
  install -d -o root -g omes -m 0750 /etc/omes
  bootstrap_file="$(mktemp /etc/omes/.bootstrap.XXXXXX)"
  trap 'rm -f "$bootstrap_file"' EXIT
  chmod 0600 "$bootstrap_file"
  echo "Create the first company OMES administrator account."
  runuser -u omes -- env PYTHONPATH="$APP_ROOT/app" OMES_DATA_DIR="$DATA_DIR" \
    "$APP_ROOT/.venv/bin/python" "$APP_ROOT/tools/bootstrap_admin.py" > "$bootstrap_file"
  cat > /etc/omes/omes.env <<EOF
OMES_ENV=production
OMES_BIND_ADDRESS=127.0.0.1
OMES_DATA_DIR=$DATA_DIR
OMES_FRONTEND_DIST=$APP_ROOT/app/frontend/dist
OMES_ALLOWED_ESTATE_ROOTS=$ESTATE_ROOT
OMES_MAX_CONCURRENT_SCANS=1
OMES_UPLOAD_MAX_FILE_BYTES=4294967296
OMES_UPLOAD_MAX_TOTAL_BYTES=10737418240
OMES_UPLOAD_MAX_FILES=100
OMES_MIN_FREE_DISK_BYTES=2147483648
EOF
  cat "$bootstrap_file" >> /etc/omes/omes.env
  chown root:omes /etc/omes/omes.env
  chmod 0640 /etc/omes/omes.env
  rm -f "$bootstrap_file"
  trap - EXIT
else
  echo "/etc/omes/omes.env already exists; preserving credentials and configuration."
fi

sed \
  -e "s|@OMES_DATA_DIR@|$DATA_DIR|g" \
  -e "s|@OMES_ESTATE_ROOT@|$ESTATE_ROOT|g" \
  "$APP_ROOT/deploy/omes.service" > /etc/systemd/system/omes.service
chmod 0644 /etc/systemd/system/omes.service
systemctl daemon-reload
systemctl enable --now omes.service

cat <<EOF

OMES service installed and started.
Data directory: $DATA_DIR
Allowlisted server source: $ESTATE_ROOT
Local health check: curl -fsS http://127.0.0.1:8080/api/health

Before inviting company users:
  1. Configure HTTPS reverse proxy using $APP_ROOT/deploy/nginx-omes.conf.
  2. Register the exact HTTPS callback at /api/auth/oidc/callback.
  3. Add company users to the OMES admin/operator/viewer identity-provider groups.
  4. Mount only authorized company source shares under $ESTATE_ROOT (or update
     OMES_ALLOWED_ESTATE_ROOTS in /etc/omes/omes.env and restart omes.service).

The first service start downloads a SHA-256-verified jetdb release. The instance
needs outbound HTTPS to GitHub releases and write access to $DATA_DIR/tools.
EOF
