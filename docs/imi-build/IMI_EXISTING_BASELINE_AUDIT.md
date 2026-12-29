# IMI Existing Baseline Audit

**Program:** IMI-MASTER-001  
**Audit type:** Repository-source inventory; not a runtime or live-market certification.  
**Branch:** imi/popebot-qwen-workbench  
**Rule:** Reuse, extend, or repair existing IMI components before creating replacements.

## 1. Repository inventory

A recursive source-tree inventory found 418 files under independent_market_intelligence:
- 142 files under app/
- 162 files under tests/
- 79 files under docs/
- remaining files include deployment, Docker, scripts, requirements, and Software Factory v2.

The main FastAPI entrypoint app/main.py is approximately 268 KB. The app already has a broad research implementation, but the large entrypoint is a maintainability and integration risk. Refactor incrementally behind tests and API contracts; do not rewrite it wholesale.

## 2. Existing capabilities identified from the IMI README and source tree

- Four horizon families: SCALP, SWING, MULTI_DAY, FUTURE_TURNING_POINT.
- Separate candidate-only independent AI family and specialist evidence contract.
- Chief decision and organization governance modules.
- Research cycle, market snapshots, immutable snapshot checksums, and provenance.
- Cost-aware walk-forward evaluation, OOS evidence, dependence diagnostics, and paired family comparisons.
- HMM, GARCH, Kalman, wave/spectral, change-point, tree/MLP, and related research diagnostics.
- Economic calendar, event/news intelligence, and market-session gating modules.
- Invention registry, invention evaluation, sandbox, and tool evidence modules.
- Paper-trading APIs and lifecycle modules.
- Nightly audit and scheduled market scan.
- Existing Android/web UI assets include dashboard.html and professional_terminal.html.
- Numerous API routers and SQLite-backed registries.

These are source-level findings. Their existence does not prove correct production wiring, valid data, calibration, or operational readiness.

## 3. Known readiness blockers from the current application README/readiness contract

- No vendor-specific licensed market-data integration and independently verified licence evidence is recorded.
- Generic provider adapters exist, but provider configuration and data suitability are not proof of actual feed quality.
- News/macro/cross-asset context requires independently verified sources and runtime validation.
- Specialist/AI provider integration is an interface boundary; successful inference, quality, calibration, and delivery to all managers are not proven by configuration alone.
- The current repository is shared with ELIA QUANT; physical repository isolation remains a documented limitation.
- Real-market validation and external independent scientific review are not recorded.
- PostgreSQL and Redis have been installed and smoke-tested, but the application README still documents multiple SQLite registries. No assumption of completed migration is allowed.
- Readiness explicitly remains NOT_READY_FOR_LIVE_OPERATION / SHADOW_RESEARCH_ONLY. Broker execution and live trading are disabled.

## 4. Required audit work before implementation

1. Map every API router, service, registry, scheduler, adapter, UI screen, and test to the master specification.
2. Identify duplicate or overlapping implementations and recommend reuse/extension/repair/defer without deleting components.
3. Inspect current runtime configuration and health/readiness using read-only diagnostics; never print secrets.
4. Inventory all SQLite databases, schema versions, and data ownership. Design a migration plan only; do not migrate.
5. Verify provider adapter tests, calendar coverage, stale-data handling, and source provenance.
6. Verify all four family workflows and Chief inbox end-to-end using synthetic test fixtures only; do not claim live-market success.
7. Verify independent AI evidence routing and advisory-only enforcement.
8. Audit UI against the required Chief, family, AI, invention, ledger, news/calendar, charts, and paper-trading screens.
9. Produce a gap matrix with evidence path, source SHA, severity, reuse decision, dependency, and acceptance test.
10. Submit the baseline report to the Chief before implementation authorization.

## 5. Explicit exclusions

- No access to or changes in ELIA QUANT, ELIA98, or YK65.
- No SQLite migration, schema migration, production service restart, or package install as part of this source inventory.
- No live data claims based only on mock/synthetic fixtures.
- No live trading, broker execution, automatic signal publication, merge, or deployment.
