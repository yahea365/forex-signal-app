#!/usr/bin/env bash
set -euo pipefail
APP_SOURCE="${1:-$(pwd)/independent_market_intelligence}"
APP_HOME="${IMI_VPS_APP_HOME:-$HOME/imi-runtime}"
ENV_SOURCE="${IMI_VPS_ENV_FILE:-$HOME/.config/imi/runtime.env}"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_FILE="$UNIT_DIR/imi-shadow.service"
SCAN_UNIT="$UNIT_DIR/imi-market-scan.service"
SCAN_TIMER="$UNIT_DIR/imi-market-scan.timer"
SCAN_INTERVAL="$(grep '^IMI_MARKET_SCAN_INTERVAL_MINUTES=' "$ENV_SOURCE" | tail -n 1 | cut -d= -f2)"
SCAN_INTERVAL="${SCAN_INTERVAL:-1440}"
if ! [[ "$SCAN_INTERVAL" =~ ^[0-9]+$ ]] || (( SCAN_INTERVAL < 15 || SCAN_INTERVAL > 1440 )); then
  echo "IMI_MARKET_SCAN_INTERVAL_MINUTES must be 15..1440" >&2; exit 6
fi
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
cat > "$SCAN_UNIT" <<EOF
[Unit]
Description=IMI scheduled research-only market and public context scan
After=imi-shadow.service network-online.target
Wants=network-online.target
[Service]
Type=oneshot
WorkingDirectory=$APP_HOME
EnvironmentFile=$ENV_SOURCE
ExecStart=$APP_HOME/.venv/bin/python -m app.run_market_scan
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=$APP_HOME/data
UMask=0077
EOF
cat > "$SCAN_TIMER" <<EOF
[Unit]
Description=Periodic IMI research-only market/context polling
[Timer]
OnBootSec=3min
OnUnitActiveSec=${SCAN_INTERVAL}min
AccuracySec=30sec
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl --user daemon-reload
if grep -Eq '^IMI_MARKET_SCAN_ENABLED=(1|true|yes)$|^IMI_FREE_CONTEXT_ENABLED=(1|true|yes)
systemctl --user --no-pager --full status imi-shadow.service
curl --fail --silent --show-error http://127.0.0.1:8018/health
curl --fail --silent --show-error http://127.0.0.1:8018/api/operations/readiness
 "$ENV_SOURCE"; then
  systemctl --user enable --now imi-market-scan.timer
else
  systemctl --user disable --now imi-market-scan.timer 2>/dev/null || true
fi
sleep 3
systemctl --user --no-pager --full status imi-shadow.service
curl --fail --silent --show-error http://127.0.0.1:8018/health
curl --fail --silent --show-error http://127.0.0.1:8018/api/operations/readiness
