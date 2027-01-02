#!/usr/bin/env bash
set -Eeuo pipefail

NAME="${1:-}"
TYPE="${2:-python}"
BASE="${FACTORY_ROOT:-/opt/imi/factory}"
OWNER="${FACTORY_RUN_USER:-imi-runner}"
PROJECT_RE='^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$'

[[ "$NAME" =~ $PROJECT_RE ]] || { echo "ERROR: Invalid project name" >&2; exit 2; }
[[ "$TYPE" == "python" ]] || { echo "ERROR: Unsupported project type" >&2; exit 2; }

TEMPLATE="$BASE/templates/python"
DEST="$BASE/projects/$NAME"

[[ -d "$TEMPLATE" ]] || { echo "ERROR: Python template missing" >&2; exit 1; }
[[ ! -e "$DEST" ]] || { echo "ERROR: Project already exists" >&2; exit 1; }

mkdir -p "$BASE/projects"
mkdir -p "$DEST"
cp -a "$TEMPLATE/." "$DEST/"

# The factory's normal caller is already imi-runner. Only root needs to chown.
if [[ "$(id -u)" -eq 0 ]]; then
  chown -R "$OWNER:$OWNER" "$DEST"
elif [[ "$(id -un)" != "$OWNER" ]]; then
  echo "ERROR: Run as root or $OWNER" >&2
  exit 1
fi

echo "PROJECT_CREATED=$NAME"
echo "PROJECT_PATH=$DEST"
