#!/usr/bin/env bash
# One-time root recovery for IMI PostgreSQL/Redis runtime credentials and backup.
# Does not migrate application data, restart services, or enable trading.
set -Eeuo pipefail
trap 'rc=$?; echo "IMI_RECOVERY_FAILED line=$LINENO exit=$rc" >&2; exit "$rc"' ERR

[[ "$EUID" -eq 0 ]] || { echo "Run this script as root." >&2; exit 2; }

RUNNER_HOME="/home/imi-runner"
APP_HOME="$RUNNER_HOME/imi-runtime"
REPO_HOME="/opt/imi/repo/independent_market_intelligence"
RUNTIME_ENV="$RUNNER_HOME/.config/imi/runtime.env"
BACKUP_DIR="$RUNNER_HOME/backups/imi"
DB_NAME="imi_research"
DB_USER="imi_app"
DB_HOST="127.0.0.1"
DB_PORT="5432"

for required in "$RUNTIME_ENV" "$REPO_HOME/deploy/imi_backup.py" "$REPO_HOME/deploy/run_imi_backup.sh" "$APP_HOME/.venv/bin/python"; do
  [[ -e "$required" ]] || { echo "Required path missing: $required" >&2; exit 3; }
done
[[ "$(stat -c %a "$RUNTIME_ENV")" == "600" ]] || chmod 600 "$RUNTIME_ENV"

systemctl is-active --quiet postgresql
systemctl is-active --quiet redis-server
pg_isready -h "$DB_HOST" -p "$DB_PORT" >/dev/null
[[ "$(redis-cli -h 127.0.0.1 ping)" == "PONG" ]]

# Recover the existing API token from the live app process or its protected
# connection file. Never print it. Abort before changing the DB if unavailable.
API_TOKEN=""
for pid in $(pgrep -u imi-runner -f 'uvicorn app.main:app' || true); do
  if [[ -r "/proc/$pid/environ" ]]; then
    API_TOKEN="$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^IMI_API_TOKEN=//p' | head -n1 || true)"
    [[ -n "$API_TOKEN" ]] && break
  fi
done
if [[ -z "$API_TOKEN" && -r "$RUNNER_HOME/.config/imi/connection.txt" ]]; then
  API_TOKEN="$(awk -F= '$1=="IMI_API_TOKEN" || $1=="API_TOKEN" {sub(/^[^=]*=/,""); print; exit}' "$RUNNER_HOME/.config/imi/connection.txt")"
fi
[[ -n "$API_TOKEN" ]] || { echo "Cannot recover IMI_API_TOKEN from protected runtime sources; refusing DB password rotation." >&2; exit 4; }

DB_PASSWORD="$(openssl rand -hex 32)"
export IMI_DB_PASSWORD="$DB_PASSWORD"
export IMI_DB_URL="postgresql://$DB_USER:$DB_PASSWORD@$DB_HOST:$DB_PORT/$DB_NAME"
export IMI_REDIS_URL="redis://127.0.0.1:6379/0"
export IMI_API_TOKEN_RECOVERED="$API_TOKEN"
export IMI_RUNNER_UID="$(id -u imi-runner)"
export IMI_RUNNER_GID="$(id -g imi-runner)"

# Ensure the application role and database exist, then rotate the role password.
ROLE_EXISTS="$(runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'")"
if [[ "$ROLE_EXISTS" != "1" ]]; then
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "CREATE ROLE $DB_USER LOGIN"
fi
DB_EXISTS="$(runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'")"
if [[ "$DB_EXISTS" != "1" ]]; then
  runuser -u postgres -- createdb -O "$DB_USER" "$DB_NAME"
fi
runuser -u postgres -- psql -v ON_ERROR_STOP=1 --set=db_password="$DB_PASSWORD" <<'SQL'
SELECT format('ALTER ROLE imi_app WITH LOGIN PASSWORD %L', :'db_password') \gexec
SQL

# Atomically update only the three required values; preserve all other settings.
python3 - <<'PY'
import os
from pathlib import Path
import tempfile

home = Path("/home/imi-runner")
target = home / ".config/imi/runtime.env"
updates = {
    "IMI_DATABASE_URL": os.environ["IMI_DB_URL"],
    "IMI_REDIS_URL": os.environ["IMI_REDIS_URL"],
    "IMI_API_TOKEN": os.environ["IMI_API_TOKEN_RECOVERED"],
}
lines = target.read_text(encoding="utf-8").splitlines()
seen = set()
out = []
for line in lines:
    key, sep, _ = line.partition("=")
    if sep and key in updates:
        out.append(f"{key}={updates[key]}")
        seen.add(key)
    else:
        out.append(line)
for key, value in updates.items():
    if key not in seen:
        out.append(f"{key}={value}")
fd, name = tempfile.mkstemp(prefix=".runtime.env.", dir=str(target.parent))
try:
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write("\n".join(out) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(name, 0o600)
    os.chown(name, int(os.environ["IMI_RUNNER_UID"]), int(os.environ["IMI_RUNNER_GID"]))
    os.replace(name, target)
finally:
    try:
        os.unlink(name)
    except FileNotFoundError:
        pass
os.chown(target, int(os.environ["IMI_RUNNER_UID"]), int(os.environ["IMI_RUNNER_GID"]))
os.chmod(target, 0o600)
PY

# Verify PostgreSQL auth and Redis without displaying credentials.
PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1 -Atqc "SELECT current_database() || ':' || current_user" | grep -Fx "$DB_NAME:$DB_USER" >/dev/null
[[ "$(redis-cli -h 127.0.0.1 ping)" == "PONG" ]]

# Install and run the verified backup utility as the unprivileged app user.
install -d -o imi-runner -g imi-runner -m 750 "$APP_HOME/deploy" "$APP_HOME/logs"
install -d -o imi-runner -g imi-runner -m 700 "$BACKUP_DIR"
install -o imi-runner -g imi-runner -m 750 "$REPO_HOME/deploy/imi_backup.py" "$APP_HOME/deploy/imi_backup.py"
install -o imi-runner -g imi-runner -m 750 "$REPO_HOME/deploy/run_imi_backup.sh" "$APP_HOME/deploy/run_imi_backup.sh"
runuser -u imi-runner -- env HOME="$RUNNER_HOME" /bin/bash "$APP_HOME/deploy/run_imi_backup.sh"

LATEST="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'imi-backup-*.tar.gz' -printf '%T@ %p\n' | sort -nr | head -n1 | cut -d' ' -f2-)"
[[ -n "$LATEST" && -s "$LATEST" ]]
[[ "$(stat -c %a "$LATEST")" == "600" ]]
tar -tzf "$LATEST" >/dev/null

# Add exactly one daily schedule; preserve all existing IMI cron jobs.
TMP="$(mktemp)"
(crontab -u imi-runner -l 2>/dev/null || true) | grep -v '# IMI_AUTO_BACKUP' > "$TMP" || true
printf '%s\n' '15 3 * * * /bin/bash /home/imi-runner/imi-runtime/deploy/run_imi_backup.sh >> /home/imi-runner/imi-runtime/logs/backup.log 2>&1 # IMI_AUTO_BACKUP' >> "$TMP"
crontab -u imi-runner "$TMP"
rm -f "$TMP"

echo "POSTGRESQL_CREDENTIALS=RECOVERED_AND_VERIFIED"
echo "REDIS=VERIFIED"
echo "RUNTIME_ENV=UPDATED_MODE_600"
echo "BACKUP=SUCCESS"
echo "BACKUP_FILE=$LATEST"
echo "BACKUP_RETENTION_DAYS=14"
echo "BACKUP_SCHEDULE=DAILY_03:15_SERVER_LOCAL_TIME"
echo "OFFSITE_BACKUP=NOT_CONFIGURED"
echo "APP_RESTARTED=NO"
echo "SQLITE_MIGRATION=NOT_PERFORMED"
echo "TRADING=DISABLED"
