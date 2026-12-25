#!/usr/bin/env bash
# IMI-only research tooling installer. Run once as root on the IMI VPS.
# Installs Grafana OSS, Prometheus, Node Exporter and an isolated MLflow server.
set -Eeuo pipefail

log(){ printf '\n[IMI-TOOLS] %s\n' "$*"; }
die(){ echo "[IMI-TOOLS][ERROR] $*" >&2; exit 1; }

[[ "$(id -u)" -eq 0 ]] || die "Run this installer as root from Termius."
[[ -r /etc/os-release ]] || die "Cannot identify operating system."
. /etc/os-release
[[ "${ID:-}" == ubuntu && "${VERSION_ID:-}" == 20.04 ]] || die "Expected Ubuntu 20.04; found ${PRETTY_NAME:-unknown}."
[[ "$(uname -m)" == x86_64 ]] || die "This pinned installer currently supports x86_64 only."

TOOLS="/opt/imi/tools"
PY311_SOURCE="/opt/imi/repo/.venv311/bin/python"
[[ -x "$PY311_SOURCE" ]] || die "Python 3.11 runtime not found at $PY311_SOURCE. No installation changes made."
install -d -m 755 "$TOOLS/python311-runtime"
if [[ ! -x "$TOOLS/python311-runtime/bin/python3.11" ]]; then
  PY311_REAL="$(readlink -f "$PY311_SOURCE")"
  [[ -x "$PY311_REAL" ]] || die "Cannot resolve the Python 3.11 runtime."
  PY311_ROOT="$(dirname "$(dirname "$PY311_REAL")")"
  cp -a "$PY311_ROOT/." "$TOOLS/python311-runtime/"
  chmod -R a+rX "$TOOLS/python311-runtime"
fi
PY311="$TOOLS/python311-runtime/bin/python3.11"
[[ -x "$PY311" ]] || die "Standalone Python 3.11 runtime is unavailable."
"$PY311" -c 'import ssl, sqlite3, sys; assert sys.version_info >= (3,11), sys.version; print("Python",sys.version.split()[0], "|", ssl.OPENSSL_VERSION, "| SQLite", sqlite3.sqlite_version)'

# Grafana may already be running after a previous interrupted attempt.
# Permit only its expected loopback listener; reject every other listener.
for port in 3000 5000 9090 9100; do
  listeners="$(ss -ltnH 2>/dev/null | awk '{print $4}' | grep -E "(:|\\])${port}$" || true)"
  if [[ -n "$listeners" ]]; then
    if [[ "$port" == "3000" && "$listeners" == "127.0.0.1:3000" ]] && systemctl is-active --quiet grafana-server; then
      log "Grafana already listens on 127.0.0.1:3000; preserving it."
      continue
    fi
    die "Port $port is already in use by an unexpected listener ($listeners). No installation changes made."
  fi
done

[[ ! -e "$TOOLS/imi-research-tools-installed" ]] || die "Installer marker already exists; refusing to reinstall."
mkdir -p "$TOOLS"
chmod 755 "$TOOLS"

log "Installing OS prerequisites (IPv4 forced for this apt invocation only)"
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::ForceIPv4=true update
apt-get -o Acquire::ForceIPv4=true install -y ca-certificates curl tar gzip adduser libfontconfig1 musl

# Create the loopback-only override before the Grafana package can start its service.
install -d -m 755 /etc/systemd/system/grafana-server.service.d
cat > /etc/systemd/system/grafana-server.service.d/imi-local-only.conf <<'UNIT'
[Service]
Environment=GF_SERVER_HTTP_ADDR=127.0.0.1
Environment=GF_SERVER_HTTP_PORT=3000
Environment=GF_AUTH_ANONYMOUS_ENABLED=false
UNIT
systemctl daemon-reload

WORK="$(mktemp -d /tmp/imi-tools.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT

log "Downloading and verifying Grafana OSS 13.4.1"
GRAFANA_DEB="grafana_13.4.1_50820429376_linux_amd64.deb"
curl -4fsSL --retry 3 "https://dl.grafana.com/grafana/release/13.4.1/$GRAFANA_DEB" -o "$WORK/$GRAFANA_DEB"
echo "df7525dc6bb7b971cc2fda58c25b9ad1823daf71954e8c2f2a57f1b2c1529850  $WORK/$GRAFANA_DEB" | sha256sum -c -
dpkg -i "$WORK/$GRAFANA_DEB" || apt-get -o Acquire::ForceIPv4=true -f install -y

log "Downloading and verifying Prometheus 3.17.0"
PROM_TAR="prometheus-3.17.0.linux-amd64.tar.gz"
curl -4fsSL --retry 3 "https://github.com/prometheus/prometheus/releases/download/v3.17.0/$PROM_TAR" -o "$WORK/$PROM_TAR"
echo "9a73a05033c76ccec9dba2285eabdd897d347186908fa79417356f915fdb9427  $WORK/$PROM_TAR" | sha256sum -c -

log "Downloading and verifying Node Exporter 1.13.1"
NODE_TAR="node_exporter-1.13.1.linux-amd64.tar.gz"
curl -4fsSL --retry 3 "https://github.com/prometheus/node_exporter/releases/download/v1.13.1/$NODE_TAR" -o "$WORK/$NODE_TAR"
echo "5c00c5234f1ee45900b25539a5a0ab82146a098c15c16a4ec3bc855b597a6477  $WORK/$NODE_TAR" | sha256sum -c -

# Resume safely after an interrupted run: preserve matching binaries and never
# overwrite an unknown existing installation.
mkdir -p "$TOOLS/prometheus" "$TOOLS/node_exporter"
mkdir -p "$WORK/prom" "$WORK/node"
tar -xzf "$WORK/$PROM_TAR" -C "$WORK/prom" --strip-components=1
tar -xzf "$WORK/$NODE_TAR" -C "$WORK/node" --strip-components=1

id prometheus >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin prometheus
id node-exporter >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin node-exporter
id mlflow >/dev/null 2>&1 || useradd --system --home-dir "$TOOLS/mlflow" --create-home --shell /usr/sbin/nologin mlflow

install -d -o root -g root -m 755 "$TOOLS/prometheus" "$TOOLS/node_exporter"
if [[ -x "$TOOLS/prometheus/prometheus" ]]; then
  "$TOOLS/prometheus/prometheus" --version 2>&1 | grep -q 'version 3.17.0' || die "Existing Prometheus binary is not 3.17.0; refusing to overwrite."
else
  install -m 755 "$WORK/prom/prometheus" "$TOOLS/prometheus/prometheus"
fi
if [[ -x "$TOOLS/prometheus/promtool" ]]; then
  "$TOOLS/prometheus/promtool" --version 2>&1 | grep -q 'version 3.17.0' || die "Existing promtool binary is not 3.17.0; refusing to overwrite."
else
  install -m 755 "$WORK/prom/promtool" "$TOOLS/prometheus/promtool"
fi
# Prometheus 3.x removed the legacy consoles/ and console_libraries/ assets.
if [[ -e "$TOOLS/node_exporter/node_exporter" ]]; then
  "$TOOLS/node_exporter/node_exporter" --version 2>&1 | grep -q '1.13.1' || die "Existing Node Exporter binary is not 1.13.1; refusing to overwrite."
else
  install -m 755 "$WORK/node/node_exporter" "$TOOLS/node_exporter/node_exporter"
fi

install -d -o prometheus -g prometheus -m 755 /etc/prometheus /var/lib/prometheus
cat > /etc/prometheus/prometheus.yml <<'YAML'
global:
  scrape_interval: 30s
  evaluation_interval: 30s
scrape_configs:
  - job_name: prometheus
    static_configs:
      - targets: ["127.0.0.1:9090"]
  - job_name: imi-vps
    static_configs:
      - targets: ["127.0.0.1:9100"]
YAML
chown root:prometheus /etc/prometheus/prometheus.yml
chmod 640 /etc/prometheus/prometheus.yml
chown -R root:prometheus "$TOOLS/prometheus"
chown -R prometheus:prometheus /var/lib/prometheus

cat > /etc/systemd/system/imi-prometheus.service <<'UNIT'
[Unit]
Description=Prometheus monitoring for IMI VPS
After=network-online.target
Wants=network-online.target

[Service]
User=prometheus
Group=prometheus
Type=simple
ExecStart=/opt/imi/tools/prometheus/prometheus --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/var/lib/prometheus --storage.tsdb.retention.time=15d --storage.tsdb.retention.size=5GB --web.listen-address=127.0.0.1:9090
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=/var/lib/prometheus

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/imi-node-exporter.service <<'UNIT'
[Unit]
Description=Prometheus Node Exporter for IMI VPS
After=network-online.target
Wants=network-online.target

[Service]
User=node-exporter
Group=node-exporter
Type=simple
ExecStart=/opt/imi/tools/node_exporter/node_exporter --web.listen-address=127.0.0.1:9100
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
ProtectHome=true
ProtectSystem=strict

[Install]
WantedBy=multi-user.target
UNIT

log "Installing isolated MLflow 3.19.0 environment"
install -d -o mlflow -g mlflow -m 750 "$TOOLS/mlflow" "$TOOLS/mlflow/data" "$TOOLS/mlflow/artifacts"
"$PY311" -m venv "$TOOLS/mlflow-venv"
"$TOOLS/mlflow-venv/bin/python" -m pip install --upgrade pip
"$TOOLS/mlflow-venv/bin/python" -m pip install --no-cache-dir "mlflow==3.19.0"
chown -R mlflow:mlflow "$TOOLS/mlflow" "$TOOLS/mlflow-venv"

cat > /etc/systemd/system/imi-mlflow.service <<'UNIT'
[Unit]
Description=MLflow tracking server for IMI research
After=network-online.target
Wants=network-online.target

[Service]
User=mlflow
Group=mlflow
Type=simple
WorkingDirectory=/opt/imi/tools/mlflow
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/imi/tools/mlflow-venv/bin/mlflow server --backend-store-uri sqlite:////opt/imi/tools/mlflow/data/mlflow.db --default-artifact-root file:///opt/imi/tools/mlflow/artifacts --host 127.0.0.1 --port 5000
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=/opt/imi/tools/mlflow

[Install]
WantedBy=multi-user.target
UNIT

log "Grafana loopback-only override was installed before package startup"

install -d -m 755 /etc/grafana/provisioning/datasources
cat > /etc/grafana/provisioning/datasources/imi-prometheus.yaml <<'YAML'
apiVersion: 1
datasources:
  - name: IMI Prometheus
    type: prometheus
    access: proxy
    url: http://127.0.0.1:9090
    isDefault: true
    editable: false
YAML

systemctl daemon-reload
systemctl enable --now imi-node-exporter.service imi-prometheus.service imi-mlflow.service grafana-server.service
systemctl restart grafana-server.service

log "Waiting for local health endpoints"
for spec in "9100:/metrics" "9090:/-/healthy" "5000:/"; do
  port="${spec%%:*}"
  path="${spec#*:}"
  ok=0
  for attempt in $(seq 1 30); do
    if curl -fsS --max-time 2 "http://127.0.0.1:$port$path" >/dev/null; then ok=1; break; fi
    sleep 2
  done
  [[ "$ok" -eq 1 ]] || die "Health check failed for 127.0.0.1:$port$path. Inspect systemctl status and journalctl."
done
curl -fsS --max-time 3 http://127.0.0.1:3000/api/health >/dev/null || die "Grafana health check failed."

printf '%s\n' "installed_at=$(date -u +%FT%TZ)" "grafana=13.4.1" "prometheus=3.17.0" "node_exporter=1.13.1" "mlflow=3.19.0" > "$TOOLS/imi-research-tools-installed"
chmod 644 "$TOOLS/imi-research-tools-installed"

log "INSTALLATION VERIFIED"
echo "Grafana:    http://127.0.0.1:3000"
echo "Prometheus: http://127.0.0.1:9090"
echo "MLflow:     http://127.0.0.1:5000"
echo "Node metrics: http://127.0.0.1:9100/metrics"
echo "All services are loopback-only; no public ports or firewall rules were changed."
echo "Tool data is stored under $TOOLS/mlflow and /var/lib/prometheus."
