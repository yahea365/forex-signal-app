# IMI Build Work Packages

**Parent specification:** `docs/imi-build/IMI_MASTER_BUILD_SPEC.md`  
**Program:** IMI-MASTER-001  
**Status:** Chief implementation authorization recorded 2026-12-30. Execution begins with WP-00A reuse/gap evidence, then proceeds in dependency order; Qwen is paused.

## Dependency order

| ID | Work package | Main outputs | Depends on |
|---|---|---|---|
| WP-00 | Factory and governance | Safe executor, task orchestration, Chief approvals, artifact handover | Factory v2 |\n| WP-00A | Existing IMI baseline audit | File/test inventory, reuse map, blockers, data/runtime/UI integration map | WP-00 |
| WP-01 | Platform foundation | API contracts, service layout, config/secrets, Postgres/Redis adapters, migrations | WP-00 |
| WP-02 | Data-source and quality layer | Provider registry, price/news/calendar ingestion, freshness and provenance | WP-01 |
| WP-03 | Market anatomy research | Microstructure, liquidity, order-flow, adverse selection, volatility/regime modules | WP-02 |
| WP-04 | Four signal families | Independent SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT pipelines | WP-02, WP-03 |
| WP-05 | AI advisory and invention lab | Qwen/Ollama advisory contracts, evidence format, offline tool evaluation proposals | WP-03, WP-04 |
| WP-06 | Chief governance and ledger | Inbox, approve/reject, immutable decision log, lifecycle and audit APIs | WP-00, WP-04, WP-05 |
| WP-07 | UI and charts | Institutional dark Android-first experience, family views, charts, news, ledger | WP-01, WP-04, WP-06 |
| WP-08 | Paper trading and evaluation | $100 / 0.01-lot simulator, event ledger, realistic costs, OOS backtests | WP-02, WP-04, WP-06 |
| WP-09 | Reliability and security | Monitoring, backups/restore, threat model, SBOM, dependency and access checks | WP-01-WP-08 |
| WP-10 | Release and handover | Versioned source, reproducible build, runbooks, migration/rollback, evidence bundle | WP-00-WP-09 |

## Work package acceptance criteria

### WP-00 — Factory and governance
- One authenticated command creates an IMI-only build campaign with stable request ID.
- Every stage transition binds role, authenticated event, task version, exact source SHA, and evidence.
- A bounded executor works only in a disposable isolated workspace; no arbitrary shell commands from user manifests.
- Worker has no GitHub write token, production secrets, broker credentials, or ELIA checkout.
- A non-Qwen deterministic engineering review and independent QA bind to the same exact SHA; Qwen remains paused and is not a gate.
- Malformed, stale, fabricated, or missing evidence blocks the task.
- Final delivery is an artifact for review; no automatic commit, push, merge, or deploy.


### WP-00A — Existing IMI baseline audit
- Inventory every existing source, test, API router, data adapter, UI screen, database registry, deployment file, and workflow in the current IMI tree.
- Build a reuse/extend/repair/defer map; preserve existing capabilities and avoid a greenfield rewrite.
- Record the current monolithic entrypoint and refactor only behind tests and stable API contracts.
- Reconcile current SQLite stores with the installed PostgreSQL/Redis services; no data migration until a separate migration and restore test passes.
- Verify current readiness blockers, including licensed market-data proof, independent specialist/AI integration, shared-repository isolation, real-market validation, and external scientific review.
- Produce a baseline report bound to exact source SHA and independent QA evidence.

### WP-01 — Platform foundation
- Document service boundaries, API schemas, configuration contract, health endpoints, and resource budget.
- PostgreSQL/Redis integration tested without destructive migration of existing SQLite stores.
- Migrations are versioned, reversible where practical, and tested against disposable data.
- Secret values never appear in source, artifacts, logs, or diagnostics.

### WP-02 — Data-source and quality layer
- Every adapter emits source ID, instrument, value, event/receive timestamps, timezone, freshness, and quality status.
- Stale/malformed/unlicensed data is rejected or explicitly degraded; no silent invalid fallback.
- Provider timeout isolation and circuit-breaker behavior have deterministic tests.
- Holiday/session coverage includes US, UK, Eurozone/Germany, Japan, Australia, and Switzerland.

### WP-03 — Market anatomy research
- Research components expose inputs, assumptions, outputs, limitations, and reproducible tests.
- Microstructure and order-flow models are enabled only where the data granularity supports them.
- Model outputs include uncertainty and cannot directly publish a signal.

### WP-04 — Four signal families
- Each family has separate manager interface, config, candidate lifecycle, reports, and evaluation.
- Signal schema includes side, pair, timestamp/timezone, entry/zone, invalidation/SL, TP1-TP3, source, confidence/evidence, costs, and status.
- Candidates are not automatically published; Chief decision is required.
- No synthetic candidates or unsupported performance claims.

### WP-05 — AI advisory and invention lab
- Future AI-advisory integrations (including Qwen/Ollama) are advisory-only and schema validated; Qwen is paused and must not be invoked until separately reactivated.
- Every recommendation includes evidence references, limitations, and confidence; malformed output is blocked.
- Invention Lab proposals require offline tests and Chief approval before integration.
- AI has no write access to production data, signal publication, broker execution, or Chief decisions.

### WP-06 — Chief governance and ledger
- Chief inbox displays evidence, family, source/time, risks, model versions, and approve/reject actions.
- Decisions are append-only and traceable to exact candidate and implementation versions.
- Unauthorized actor, duplicate, stale version, and mismatched evidence tests pass.

### WP-07 — UI and charts
- Premium dark institutional design system with accessible contrast and responsive Android layouts.
- Chief room, family workspaces, AI advisory, invention lab, ledger, news/calendar, charts, and paper trading are connected to real API data.
- UI clearly distinguishes advisory, candidate, approved, rejected, simulated, and historical states.

### WP-08 — Paper trading and evaluation
- Simulator is isolated from live broker pathways; broker execution is hard-disabled.
- $100 virtual balance and 0.01 lot are explicit initial assumptions, not universal contract-size assumptions.
- Costs, slippage, pip value, session state, and instrument specification are included.
- Backtests use chronological splits, out-of-sample evaluation, leakage checks, and reproducible seeds.

### WP-09 — Reliability and security
- Monitoring and health checks cover app, database, cache, data ingestion, model inference, and background jobs.
- Backup encryption, off-host storage, retention, and restore drill are demonstrated.
- Threat model, dependency inventory/SBOM, static analysis, and access review are included.
- No open admin/database/metrics ports without an explicit authenticated access boundary.

### WP-10 — Release and handover
- Source bundle and all outputs are versioned and checksummed.
- Installation, upgrade, migration, rollback, restore, monitoring, and incident runbooks are complete.
- Exact-SHA deterministic engineering review and independent QA evidence accompany the delivery.
- Every known limitation is documented; no partial prototype is described as complete.

## Delivery sequence

1. Close WP-00 before any autonomous code-writing worker is enabled.
2. Produce architecture and threat model before implementation authorization.
3. Build WP-01 and WP-02 first; verify data quality before market logic.
4. Implement WP-03 and WP-04 in small, independently testable increments.
5. Add WP-05 and WP-06 so AI advice and Chief decisions are enforced, not merely UI labels.
6. Implement WP-07 and WP-08 against stable contracts.
7. Complete WP-09, then WP-10.
8. Keep each work package independently reviewable and releasable. Any blocked dependency stops downstream execution.

## Explicit non-goals

- No changes to ELIA QUANT, ELIA98, or YK65.
- No live broker order execution or automatic trading.
- No automatic signal publication.
- No auto-merge, production deployment, or privileged execution.
- No unverified data source, fabricated metrics, or quota-driven synthetic signals.
