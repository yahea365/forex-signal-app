#!/usr/bin/env bash
set -Eeuo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

ROOT="$TMP/factory"
BIN="$TMP/bin"
mkdir -p "$ROOT/templates/python/tests" "$ROOT/projects" "$ROOT/logs" "$BIN"
install -m 755 "$HERE/create-project.sh" "$ROOT/create-project.sh"
install -m 755 "$HERE/build-test.sh" "$ROOT/build-test.sh"
install -m 755 "$HERE/run-project.sh" "$ROOT/run-project.sh"

cat > "$ROOT/templates/python/Dockerfile" <<'EOF'
FROM python:3.12-slim
WORKDIR /app
COPY . .
CMD ["python", "main.py"]
EOF
cat > "$ROOT/templates/python/main.py" <<'EOF'
print("factory smoke")
EOF
cat > "$ROOT/templates/python/tests/test_main.py" <<'EOF'
import unittest
class SmokeTest(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(True)
EOF

cat > "$BIN/docker" <<'EOF'
#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' "$*" >> "$DOCKER_CALL_LOG"
exit 0
EOF
chmod +x "$BIN/docker"

export FACTORY_ROOT="$ROOT"
export FACTORY_RUN_USER="$(id -un)"
export FACTORY_DOCKER_HOST=""
export FACTORY_DOCKER_BIN="$BIN/docker"
export DOCKER_CALL_LOG="$TMP/docker-calls.log"

bash "$HERE/factoryctl" create test-project
test -f "$ROOT/projects/test-project/main.py"
LIST_OUTPUT="$(bash "$HERE/factoryctl" list)"
[[ "$LIST_OUTPUT" == *"test-project"* ]]
STATUS_OUTPUT="$(bash "$HERE/factoryctl" status test-project)"
[[ "$STATUS_OUTPUT" == *"STATE=PRESENT"* ]]
set -x
export SHELLOPTS
if ! bash "$HERE/factoryctl" build test-project > "$TMP/build.out" 2>&1; then
  cat "$TMP/build.out"
  bash -x "$ROOT/build-test.sh" test-project || true
  exit 1
fi
grep -Fxq 'RESULT=SUCCESS' "$TMP/build.out"
bash "$HERE/factoryctl" logs test-project > "$TMP/logs.out" 2>/dev/null || true
grep -q 'docker build' "$DOCKER_CALL_LOG"
grep -q 'docker run' "$DOCKER_CALL_LOG"

if bash "$HERE/factoryctl" create '../bad' >/dev/null 2>&1; then
  echo "path traversal should have been rejected" >&2
  exit 1
fi
if bash "$HERE/factoryctl" create test-project >/dev/null 2>&1; then
  echo "duplicate project should have been rejected" >&2
  exit 1
fi

echo "CANONICAL_FACTORY_SCRIPT_TESTS=PASS"
