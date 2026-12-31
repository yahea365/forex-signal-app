#!/usr/bin/env bash
set -Eeuo pipefail

NAME="${1:-}"
BASE="${FACTORY_ROOT:-/opt/imi/factory}"
RUN_USER="${FACTORY_RUN_USER:-imi-runner}"
DOCKER_HOST_VALUE="${FACTORY_DOCKER_HOST:-unix:///run/user/1000/docker.sock}"
DOCKER_BIN="${FACTORY_DOCKER_BIN:-docker}"
PROJECT_RE='^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$'

[[ "$NAME" =~ $PROJECT_RE ]] || { echo "ERROR: Invalid project name" >&2; exit 2; }
PROJECT="$BASE/projects/$NAME"
IMAGE="imi-factory-$NAME:latest"

[[ -d "$PROJECT" ]] || { echo "ERROR: Project not found" >&2; exit 1; }
[[ -x "$BASE/run-project.sh" ]] || { echo "ERROR: run-project.sh missing or not executable" >&2; exit 1; }

run_docker() {
  if [[ "$(id -un)" == "$RUN_USER" ]]; then
    if [[ -n "$DOCKER_HOST_VALUE" ]]; then
      env DOCKER_HOST="$DOCKER_HOST_VALUE" "$DOCKER_BIN" "$@"
    else
      "$DOCKER_BIN" "$@"
    fi
  elif [[ "$(id -u)" -eq 0 ]]; then
    if [[ -n "$DOCKER_HOST_VALUE" ]]; then
      runuser -u "$RUN_USER" -- env DOCKER_HOST="$DOCKER_HOST_VALUE" "$DOCKER_BIN" "$@"
    else
      runuser -u "$RUN_USER" -- "$DOCKER_BIN" "$@"
    fi
  else
    echo "ERROR: Run as $RUN_USER or root; current user is $(id -un)" >&2
    return 1
  fi
}

echo "=== BUILD: $NAME ==="
run_docker build -t "$IMAGE" "$PROJECT"

echo "=== UNIT TESTS ==="
"$BASE/run-project.sh" "$NAME" "$IMAGE" python -m unittest discover -s tests -v

echo "=== APPLICATION TEST ==="
"$BASE/run-project.sh" "$NAME" "$IMAGE"

echo "RESULT=SUCCESS"
