# IMI implementation and reliability register

This register is the working scope for Independent Market Intelligence (IMI). It does not authorize live trading, broker routing, or external AI access.

## 1. Organization and research decision process
- One central Director / Research Director owns final coordination and approves additions to the research process.
- Four independent research families, each with its own manager, tools, evidence, and reports:
  1. SCALP
  2. SWING
  3. MULTI_DAY
  4. FUTURE_TURNING_POINT
- Family priority: SCALP → SWING → MULTI_DAY → FUTURE_TURNING_POINT.
- Chief Decision Engineer performs the final family-level review; the central Director retains final organizational approval.
- Add tools and capabilities without removing existing components. Keep IMI isolated from ELIA QUANT, ELIA98, and YK65.

## 2. Research, market data, and quality controls
- Shadow research only until separately approved; broker order placement, live trading, and signal emission remain disabled.
- Use verifiable market data; current configured market feed is BiQuote read-only. Do not fabricate holiday candles or fill missing data with synthetic prices.
- Keep transaction costs explicit; unknown spread, commission, swap, or slippage must remain unknown rather than silently assumed zero.
- Evaluate candidates with out-of-sample and walk-forward methods, calibration, audit receipts, and net expectancy after costs.
- No invented win-rate or performance claims. Research quality targets are acceptance criteria, not achieved results.
- Retain auditable candidate history and nightly/weekly quality reports.
- External AI/specialist gateway stays disabled until the operator explicitly supplies and approves a provider, endpoint, credentials, and allowed hosts.

## 3. Product and application scope
- Professional Android application, not only a web page or ZIP archive.
- Main research terminal with chart page, news page, DXY index and chart, and signal/research cards.
- Four visually distinct family cards with timestamp, symbol, direction, entry, stop loss, and targets; show confidence only when actually calculated and validated.
- Research/audit ledger keeps a signal visible until the next signal of the same family for the same instrument supersedes it.
- Nightly evaluator and weekly quality-improvement reports.
- App-first output; Telegram integration is later and must not bypass audit or operator controls.
- No production orders, broker routing, or real-money trading.

## 4. VPS services and observability
- Existing services to retain and verify: PostgreSQL, Redis, Prometheus, Node Exporter, Grafana, and MLflow.
- Existing local-only service endpoints: IMI API 127.0.0.1:8018; MLflow 127.0.0.1:5000; Prometheus 127.0.0.1:9090; Node Exporter 127.0.0.1:9100; Grafana 127.0.0.1:3000.
- Confirm application-level PostgreSQL and Redis connections separately; server process status or ping alone is not proof of application integration.
- MLflow currently uses SQLite and local artifacts; migrate to PostgreSQL only after backup, schema/driver verification, migration test, and rollback plan.
- Keep all internal services bound to localhost unless a separately reviewed authenticated access path is approved.
- Replace cron supervision of the IMI API with persistent systemd only after systemd health checks pass; preserve Cloudflare tunnel and GitHub runner watchdog.

## 5. Build and packaging reliability toolchain

### Python/backend
- Python 3.11 pinned in CI.
- uv for deterministic/fast dependency installation and resolution.
- pip, pip check, compileall, pytest, and import smoke tests.
- build and twine for wheel creation and package metadata validation when a distributable project exists.
- ruff for Python linting; pip-audit for dependency vulnerability reporting.
- Requirements files and lockfiles must be parsed and validated before deployment; deploy only after CI passes.

### Shell, workflow, and OS packages
- bash -n and ShellCheck for deployment scripts.
- yamllint and actionlint for GitHub Actions workflow validation.
- dpkg --audit and apt-get check for Debian package database consistency.
- Package installation should be noninteractive, version-aware, logged, and verified after installation. Never repair package databases blindly during a deployment.

### Android
- JDK 17 (Temurin) and the project's Gradle Wrapper.
- Android SDK command-line/platform/build tools, including aapt2, apkanalyzer, zipalign, and apksigner through the SDK.
- Build a debug APK in CI when an Android Gradle project is present; validate APK contents/signature and retain build artifacts for inspection.
- Keep Android SDK/build caches on GitHub-hosted CI where possible rather than consuming VPS RAM/disk. Install Android SDK on the VPS only if a real local build requirement is established.
- Use Gradle dependency verification/locking and avoid unpinned global Gradle installs.

## 6. Deployment gates
1. Static validation and package-manifest parsing.
2. Unit tests and import/startup smoke tests.
3. Build artifact validation.
4. Deployment to the isolated shadow runtime.
5. Health and authenticated API checks.
6. Confirm trading and signal emission are disabled.
7. Only then switch service supervision or retire old cron entries.
8. Preserve backups and a rollback path for every persistent-state or service-manager change.

## 7. Current implementation status
- Grafana, Prometheus, Node Exporter, MLflow, PostgreSQL, and Redis have been installed on the VPS; application-level integration remains a separate verification task.
- IMI API is currently observed on localhost:8018, but was previously supervised by per-minute cron scripts.
- The new workflow `.github/workflows/imi-vps-reliability.yml` adds CI package/build validation and a guarded Runner job to move API supervision to user systemd while preserving unrelated cron jobs.
- Workflow execution and service migration must be marked complete only after the actual GitHub Actions job reports success and the VPS health checks pass.
