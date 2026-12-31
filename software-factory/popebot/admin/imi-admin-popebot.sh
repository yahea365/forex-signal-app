#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="/home/imi-runner/popebot-imi"
TOKEN_FILE="/home/imi-runner/imi-runtime/software-factory/bridge/.bridge-token"
BRIDGE_HEALTH="http://172.18.0.1:8091/health"
LOCAL_PING="http://127.0.0.1/api/ping"
SERVICE="event-handler"

[[ "$EUID" -eq 0 ]] || { echo "Must run as root" >&2; exit 1; }
[[ -d "$PROJECT_DIR" ]] || { echo "Popebot project directory missing" >&2; exit 2; }
cd "$PROJECT_DIR"

dc() {
  docker compose -f docker-compose.yml -f docker-compose.custom.yml "$@"
}

show_status() {
  echo "=== EXISTING POPEBOT EVENT HANDLER ==="
  dc ps "$SERVICE"
  local cid
  cid="$(dc ps -q "$SERVICE" | head -1)"
  if [[ -n "$cid" ]]; then
    docker inspect "$cid" --format 'name={{.Name}} image={{.Config.Image}} state={{.State.Status}} user={{.Config.User}}'
    docker inspect "$cid" --format '{{range .Mounts}}{{println .Destination "readonly=" .RW}}{{end}}' | grep -E 'commands|create-agent-job|imi-factory-bridge-token|docker.sock' || true
  fi
  printf "Popebot ping: "
  curl -sS -o /dev/null -w 'HTTP %{http_code}\n' --max-time 5 "$LOCAL_PING" || true
  printf "Factory Bridge: "
  curl -fsS --max-time 5 "$BRIDGE_HEALTH" || true
}

wait_health() {
  local ok=0
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 2 "$LOCAL_PING" >/dev/null; then
      ok=1
      break
    fi
    sleep 1
  done
  [[ "$ok" -eq 1 ]] || { echo "Popebot HTTP ping did not recover" >&2; return 1; }
  curl -fsS --max-time 5 "$BRIDGE_HEALTH" >/dev/null
}

deploy_event_handler() {
  local ts backup
  ts="$(date -u +%Y%m%dT%H%M%SZ)"
  backup="$PROJECT_DIR/docker-compose.custom.yml.pre-factory-$ts"
  [[ -s "$TOKEN_FILE" ]] || { echo "Bridge token file missing" >&2; exit 2; }
  [[ -s "$PROJECT_DIR/custom-event-handler/commands/index.js" ]] || { echo "Popebot command override missing" >&2; exit 2; }
  [[ -s "$PROJECT_DIR/custom-event-handler/commands/factory.js" ]] || { echo "Factory command handler missing" >&2; exit 2; }
  [[ -s "$PROJECT_DIR/custom-event-handler/tools/create-agent-job.js" ]] || { echo "Native agent-job override missing" >&2; exit 2; }
  [[ -s "$PROJECT_DIR/agents/software-factory/SYSTEM.md" ]] || { echo "Factory execution scope missing" >&2; exit 2; }
  command -v setfacl >/dev/null 2>&1 || { echo "setfacl is required; install the acl package first" >&2; exit 2; }

  cp -a docker-compose.custom.yml "$backup"
  setfacl -m u:1001:r "$TOKEN_FILE"
  dc config --quiet

  if ! dc up -d --no-deps --force-recreate "$SERVICE"; then
    cp -a "$backup" docker-compose.custom.yml
    setfacl -x u:1001 "$TOKEN_FILE" 2>/dev/null || true
    dc up -d --no-deps --force-recreate "$SERVICE" || true
    echo "Popebot deployment failed; previous compose configuration restored" >&2
    exit 1
  fi

  if ! wait_health; then
    cp -a "$backup" docker-compose.custom.yml
    setfacl -x u:1001 "$TOKEN_FILE" 2>/dev/null || true
    dc up -d --no-deps --force-recreate "$SERVICE" || true
    echo "Popebot health check failed; previous compose configuration restored" >&2
    exit 1
  fi

  echo "POPEBOT_EVENT_HANDLER_DEPLOY=SUCCESS"
  echo "COMPOSE_BACKUP=$backup"
  show_status
}

case "${1:-}" in
  status)
    [[ "$#" -eq 1 ]] || { echo "Usage: imi-admin popebot-status" >&2; exit 2; }
    show_status
    ;;
  deploy)
    [[ "$#" -eq 1 ]] || { echo "Usage: imi-admin popebot-deploy" >&2; exit 2; }
    deploy_event_handler
    ;;
  restart)
    [[ "$#" -eq 1 ]] || { echo "Usage: imi-admin popebot-restart" >&2; exit 2; }
    dc restart "$SERVICE"
    wait_health
    show_status
    ;;
  *)
    echo "Unsupported Popebot admin action" >&2
    exit 2
    ;;
esac
