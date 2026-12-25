#!/usr/bin/env bash
set -Eeuo pipefail
APP_HOME="/home/imi-runner/imi-runtime"
ENV_FILE="/home/imi-runner/.config/imi/runtime.env"
test -s "$ENV_FILE"
set -a
source "$ENV_FILE"
set +a
test -n "${IMI_DATABASE_URL:-}"
export LD_LIBRARY_PATH="$APP_HOME/.runtime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$APP_HOME/.venv/bin/python" "$APP_HOME/deploy/imi_backup.py"
