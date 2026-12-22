#!/usr/bin/env bash
set -euo pipefail
APP_SOURCE="${1:-$(pwd)/independent_market_intelligence}"
APP_HOME="${IMI_VPS_APP_HOME:-$HOME/imi-runtime}"
ENV_SOURCE="${IMI_VPS_ENV_FILE:-$HOME/.config/imi/runtime.env}"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_FILE="$UNIT_DIR/imi-shadow.service"
if [[ ! -f "$APP_SOURCE/app/main.py" || ! -f "$APP_SOURCE/requirements-runtime.txt" ]]; then echo "IMI source tree not found: $APP_SOURCE" >&2; exit 2; fi
if [[ ! -f "$ENV_SOURCE" ]]; then echo "Runtime env file missing: $ENV_SOURCE" >&2; exit 3; fi
if ! grep -q '^IMI_ENV=production$' "$ENV_SOURCE"; then echo "Runtime config must set IMI_ENV=production." >&2; exit 4; fi
if ! grep -Eq '^IMI_API_TOKEN=.{32,}$' "$ENV_SOURCE"; then echo "Runtime env must include IMI_API_TOKEN with 32+ characters." >&2; exit 5; fi
mkdir -p "$APP_HOME" "$UNIT_DIR" "$HOME/.config/imi"
rsync -a --delete --exclude=data/ --exclude=.env "$APP_SOURCE/" "$APP_HOME/"
python3.11 -m venv "$APP_HOME/.venv"
"$APP_HOME/.venv/bin/python" -m pip install --upgrade pip
"$APP_HOME/.venv/bin/python" -m pip install -r "$APP_HOME/requirements-runtime.txt"
chmod 600 "$ENV_SOURCE"
cat > "$UNIT_FILE" <<EOF
[Unit]
Description=Independent Market Intelligence shadow research service
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
WorkingDirectory=$APP_HOME
EnvironmentFile=$ENV_SOURCE
ExecStart=$APP_HOME/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8018
Restart=on-failure
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=$APP_HOME/data
UMask=0077
[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now imi-shadow.service
sleep 3
systemctl --user --no-pager --full status imi-shadow.service
curl --fail --silent --show-error http://127.0.0.1:8018/health
curl --fail --silent --show-error http://127.0.0.1:8018/api/operations/readiness
