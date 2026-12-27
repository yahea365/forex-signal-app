#!/usr/bin/env bash
set -euo pipefail

APP_SOURCE="${1:-$(pwd)/independent_market_intelligence}"
APP_HOME="${IMI_VPS_APP_HOME:-$HOME/imi-runtime}"
ENV_SOURCE="${IMI_VPS_ENV_FILE:-$HOME/.config/imi/runtime.env}"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_FILE="$UNIT_DIR/imi-shadow.service"
SCAN_UNIT="$UNIT_DIR/imi-market-scan.service"
SCAN_TIMER="$UNIT_DIR/imi-market-scan.timer"

if [[ ! -f "$ENV_SOURCE" ]]; then
  echo "Runtime env file missing: $ENV_SOURCE" >&2
  exit 3
fi
if ! grep -q '^IMI_ENV=production$' "$ENV_SOURCE"; then
  echo "Runtime config must set IMI_ENV=production." >&2
  exit 4
fi
if ! grep -Eq '^IMI_API_TOKEN=.{32,}$' "$ENV_SOURCE"; then
  echo "Runtime env must include IMI_API_TOKEN with 32+ characters." >&2
  exit 5
fi
SCAN_INTERVAL="$(grep '^IMI_MARKET_SCAN_INTERVAL_MINUTES=' "$ENV_SOURCE" || true)"
SCAN_INTERVAL="${SCAN_INTERVAL##*=}"
SCAN_INTERVAL="${SCAN_INTERVAL:-1440}"
if ! [[ "$SCAN_INTERVAL" =~ ^[0-9]+$ ]] || (( SCAN_INTERVAL < 15 || SCAN_INTERVAL > 1440 )); then
  echo "IMI_MARKET_SCAN_INTERVAL_MINUTES must be 15..1440" >&2
  exit 6
fi
if [[ ! -f "$APP_SOURCE/app/main.py" || ! -f "$APP_SOURCE/requirements-runtime.txt" ]]; then
  echo "IMI source tree not found: $APP_SOURCE" >&2
  exit 2
fi

mkdir -p "$APP_HOME" "$UNIT_DIR" "$HOME/.config/imi" "$APP_HOME/logs" "$APP_HOME/deploy" "$APP_HOME/.runtime/lib"
# Pause the minute-level cron supervisor while code and dependencies are staged.
MAINTENANCE_LOCK="$APP_HOME/.maintenance.lock"
install -m 600 /dev/null "$MAINTENANCE_LOCK"
DEPLOY_SUCCESS=false
cleanup_maintenance_lock() {
  if [[ "$DEPLOY_SUCCESS" == true ]]; then rm -f "$MAINTENANCE_LOCK"; fi
}
trap cleanup_maintenance_lock EXIT
# Preserve app/data: the former tar --exclude=data removed this required Python package.
tar --exclude=.env --exclude=.venv -cf - -C "$APP_SOURCE" . | tar -xf - -C "$APP_HOME/"
# setup-python uses a private Python build; ship its shared runtime library with this app.
PYTHON_PREFIX="$(python3.11 -c 'import sys; print(sys.prefix)')"
PYTHON_LIB="$PYTHON_PREFIX/lib/libpython3.11.so.1.0"
if [[ ! -f "$PYTHON_LIB" ]]; then
  PYTHON_LIB="$(find "$PYTHON_PREFIX" -name 'libpython3.11.so.1.0' -type f -print -quit)"
fi
if [[ ! -f "$PYTHON_LIB" ]]; then
  echo "Missing libpython3.11.so.1.0 under $PYTHON_PREFIX" >&2
  exit 9
fi
install -m 755 "$PYTHON_LIB" "$APP_HOME/.runtime/lib/libpython3.11.so.1.0"
export LD_LIBRARY_PATH="$APP_HOME/.runtime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
python3.11 -m venv "$APP_HOME/.venv"
"$APP_HOME/.venv/bin/python" -c 'import sys; assert sys.version_info >= (3, 11); print(sys.version)'
"$APP_HOME/.venv/bin/python" -m pip install --upgrade pip
"$APP_HOME/.venv/bin/python" -m pip install -r "$APP_HOME/requirements-runtime.txt"
# Import app.main from its package root; Actions' checkout directory is the repo root,
# not the deployed app root, so a plain import here fails with ModuleNotFoundError.
(cd "$APP_HOME" && "$APP_HOME/.venv/bin/python" -c 'import app.main; print("IMI application import OK")')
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
Environment=LD_LIBRARY_PATH=$APP_HOME/.runtime/lib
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

cat > "$SCAN_UNIT" <<EOF
[Unit]
Description=IMI public context-only scan
After=imi-shadow.service network-online.target
Wants=network-online.target
[Service]
Type=oneshot
WorkingDirectory=$APP_HOME
EnvironmentFile=$ENV_SOURCE
ExecStart=/bin/bash $APP_HOME/deploy/run_free_context.sh
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=$APP_HOME/data
UMask=0077
EOF

cat > "$SCAN_TIMER" <<EOF
[Unit]
Description=Periodic IMI public context-only polling
[Timer]
OnBootSec=3min
OnUnitActiveSec=${SCAN_INTERVAL}min
AccuracySec=30sec
Persistent=true
[Install]
WantedBy=timers.target
EOF

cat > "$APP_HOME/deploy/ensure_shadow_service.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
APP_HOME="$APP_HOME"
ENV_SOURCE="$ENV_SOURCE"
mkdir -p "$APP_HOME/logs"
set -a
source "$ENV_SOURCE"
set +a
export LD_LIBRARY_PATH="$APP_HOME/.runtime/lib\${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [[ -f "$APP_HOME/.maintenance.lock" ]]; then
  echo "IMI maintenance lock active; supervisor defers restart."
  exit 0
fi
if ! curl --fail --silent http://127.0.0.1:8018/health >/dev/null 2>&1; then
  cd "$APP_HOME"
  nohup "$APP_HOME/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8018 >> "$APP_HOME/logs/service.log" 2>&1 </dev/null &
fi
EOF

cat > "$APP_HOME/deploy/run_free_context.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
APP_HOME="$APP_HOME"
ENV_SOURCE="$ENV_SOURCE"
set -a
source "$ENV_SOURCE"
set +a
export LD_LIBRARY_PATH="$APP_HOME/.runtime/lib\${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd "$APP_HOME"
# Directional scans are owned by the app scheduler; this timer collects context only.
export IMI_MARKET_SCAN_ENABLED=false
cd "$APP_HOME"
"$APP_HOME/.venv/bin/python" -m app.run_market_scan >> "$APP_HOME/logs/free-context.log" 2>&1
EOF
chmod 700 "$APP_HOME/deploy/ensure_shadow_service.sh" "$APP_HOME/deploy/run_free_context.sh"

configure_cron_supervisor() {
  echo "Configuring dedicated-user cron supervision for session-independent uptime."
  if ! command -v crontab >/dev/null 2>&1 || ! pgrep -x cron >/dev/null 2>&1; then
    echo "No active cron daemon available. A system administrator must enable user lingering or cron." >&2
    exit 7
  fi
  CONTEXT_ENABLED="$(grep '^IMI_FREE_CONTEXT_ENABLED=' "$ENV_SOURCE" || true)"
  SCAN_ENABLED="$(grep '^IMI_MARKET_SCAN_ENABLED=' "$ENV_SOURCE" || true)"
  if (( SCAN_INTERVAL < 60 )); then
    CRON_SCAN="*/${SCAN_INTERVAL} * * * *"
  elif (( SCAN_INTERVAL % 60 == 0 )); then
    CRON_SCAN="0 */$((SCAN_INTERVAL / 60)) * * *"
  else
    CRON_SCAN="0 3 * * *"
  fi
  {
    crontab -l 2>/dev/null | grep -v 'IMI_SHADOW_SERVICE' | grep -v 'IMI_FREE_CONTEXT_SCAN' || true
    echo "@reboot /bin/bash $APP_HOME/deploy/ensure_shadow_service.sh # IMI_SHADOW_SERVICE"
    echo "* * * * * /bin/bash $APP_HOME/deploy/ensure_shadow_service.sh # IMI_SHADOW_SERVICE"
    if [[ "$CONTEXT_ENABLED" =~ =(1|true|yes)$ || "$SCAN_ENABLED" =~ =(1|true|yes)$ ]]; then
      echo "$CRON_SCAN /bin/bash $APP_HOME/deploy/run_free_context.sh # IMI_FREE_CONTEXT_SCAN"
    fi
  } | crontab -
}

if systemctl --user daemon-reload 2>/dev/null && systemctl --user enable imi-shadow.service 2>/dev/null; then
  if ! systemctl --user restart imi-shadow.service 2>/dev/null; then
    echo "User-systemd restart unavailable; falling back to dedicated-user cron supervision."
    systemctl --user disable --now imi-market-scan.timer imi-shadow.service 2>/dev/null || true
    configure_cron_supervisor
    APP_UID="$(id -u)"
    pkill -TERM -u "$APP_UID" -f '[u]vicorn app.main:app' 2>/dev/null || true
    for _ in $(seq 1 30); do
      if ! pgrep -u "$APP_UID" -f '[u]vicorn app.main:app' >/dev/null 2>&1; then break; fi
      sleep 1
    done
    if pgrep -u "$APP_UID" -f '[u]vicorn app.main:app' >/dev/null 2>&1; then
      echo "Existing IMI process did not stop gracefully; maintenance lock remains for rollback." >&2
      exit 10
    fi
    rm -f "$MAINTENANCE_LOCK"
    DEPLOY_SUCCESS=true
    trap - EXIT
    /bin/bash "$APP_HOME/deploy/ensure_shadow_service.sh"
  else
    LINGER_STATE="$(loginctl show-user "$(whoami)" -p Linger --value 2>/dev/null || echo no)"
    if [[ "$LINGER_STATE" == "yes" ]]; then
      rm -f "$MAINTENANCE_LOCK"
      DEPLOY_SUCCESS=true
      trap - EXIT
      if grep -Eq '^IMI_MARKET_SCAN_ENABLED=(1|true|yes)$|^IMI_FREE_CONTEXT_ENABLED=(1|true|yes)$' "$ENV_SOURCE"; then
        systemctl --user enable --now imi-market-scan.timer
      else
        systemctl --user disable --now imi-market-scan.timer 2>/dev/null || true
      fi
      echo "IMI user-systemd service and timer configured with lingering enabled."
    else
      systemctl --user disable --now imi-market-scan.timer imi-shadow.service 2>/dev/null || true
      configure_cron_supervisor
      rm -f "$MAINTENANCE_LOCK"
      DEPLOY_SUCCESS=true
      trap - EXIT
      /bin/bash "$APP_HOME/deploy/ensure_shadow_service.sh"
      echo "User-systemd app disabled; dedicated-user cron now supervises the process independently of SSH login."
    fi
  fi
else
  configure_cron_supervisor
  APP_UID="$(id -u)"
  pkill -TERM -u "$APP_UID" -f '[u]vicorn app.main:app' 2>/dev/null || true
  for _ in $(seq 1 30); do
    if ! pgrep -u "$APP_UID" -f '[u]vicorn app.main:app' >/dev/null 2>&1; then break; fi
    sleep 1
  done
  if pgrep -u "$APP_UID" -f '[u]vicorn app.main:app' >/dev/null 2>&1; then
    echo "Existing IMI process did not stop gracefully; maintenance lock remains for rollback." >&2
    exit 10
  fi
  rm -f "$MAINTENANCE_LOCK"
  DEPLOY_SUCCESS=true
  trap - EXIT
  /bin/bash "$APP_HOME/deploy/ensure_shadow_service.sh"
  echo "IMI cron supervisor configured; previous app process was replaced."
fi
for _ in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:8018/health >/dev/null 2>&1; then break; fi
  sleep 1
done
if ! curl --fail --silent http://127.0.0.1:8018/health; then
  echo "IMI service failed health check; recent service log follows:" >&2
  tail -n 120 "$APP_HOME/logs/service.log" 2>/dev/null || true
  echo "Process diagnostics:" >&2
  pgrep -af 'uvicorn app.main:app' || true
  exit 8
fi
echo "IMI liveness health check passed; authenticated readiness is verified by the workflow step."
