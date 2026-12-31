#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT="${1:-}"
IMAGE="${2:-}"
shift 2 || true

BASE="${FACTORY_ROOT:-/opt/imi/factory}"
RUN_USER="${FACTORY_RUN_USER:-imi-runner}"
DOCKER_HOST_VALUE="${FACTORY_DOCKER_HOST:-unix:///run/user/1000/docker.sock}"
DOCKER_BIN="${FACTORY_DOCKER_BIN:-docker}"
PROJECT_RE='^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$'
IMAGE_RE='^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$'

[[ "$PROJECT" =~ $PROJECT_RE ]] || { echo "ERROR: Invalid project name" >&2; exit 2; }
[[ "$IMAGE" =~ $IMAGE_RE ]] || { echo "ERROR: Invalid image name" >&2; exit 2; }
[[ $# -ge 1 ]] || { echo "ERROR: Container command is required" >&2; exit 2; }

ARGS=(run --rm --name "imi-factory-$PROJECT" --memory="${FACTORY_MEMORY_LIMIT:-512m}" --pids-limit="${FACTORY_PID_LIMIT:-128}" --network=none --restart=no)

if [[ "$(id -un)" == "$RUN_USER" ]]; then
  if [[ -n "$DOCKER_HOST_VALUE" ]]; then
    exec env DOCKER_HOST="$DOCKER_HOST_VALUE" "$DOCKER_BIN" "${ARGS[@]}" "$IMAGE" "$@"
  else
    exec "$DOCKER_BIN" "${ARGS[@]}" "$IMAGE" "$@"
  fi
elif [[ "$(id -u)" -eq 0 ]]; then
  if [[ -n "$DOCKER_HOST_VALUE" ]]; then
    exec runuser -u "$RUN_USER" -- env DOCKER_HOST="$DOCKER_HOST_VALUE" "$DOCKER_BIN" "${ARGS[@]}" "$IMAGE" "$@"
  else
    exec runuser -u "$RUN_USER" -- "$DOCKER_BIN" "${ARGS[@]}" "$IMAGE" "$@"
  fi
else
  echo "ERROR: Run as $RUN_USER or root; current user is $(id -un)" >&2
  exit 1
fi
