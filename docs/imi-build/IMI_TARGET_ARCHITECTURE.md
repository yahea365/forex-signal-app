# IMI Target Architecture

**Program:** IMI-MASTER-001  
**Status:** Architecture proposal; implementation remains behind authenticated Chief approval.  
**Parent:** IMI_MASTER_BUILD_SPEC.md

## 1. Logical topology

The target topology is a premium Android-first UI connected only to an authenticated IMI API gateway. The gateway applies identity and policy checks, then routes requests to the Chief Decision Service, four independent signal-family services, market research, paper trading, and the decision ledger.

The market research layer consumes observations from approved provider adapters through a market-data quality layer. Calendar and session intelligence is a shared dependency. Qwen/Ollama are accessed only through a bounded AI Advisory Interface. The API persists durable records in PostgreSQL and uses Redis only for cache and short-lived coordination. Monitoring, structured logs, metrics, and audit events span all modules.

The Software Factory is a separate control plane. It creates a disposable build workspace, runs implementation and tests, obtains exact-SHA Qwen review and independent QA, then prepares a versioned delivery artifact for authenticated Chief approval. The factory must never be embedded as an unrestricted shell endpoint in the IMI application.

The first implementation may be a modular monolith with strict internal interfaces. Split services only when measured resource and reliability evidence justifies it.

## 1A. Existing repository baseline and reuse-first rule

A source-tree inventory on the workbench branch found 418 files under the current IMI application tree: 142 under app, 162 tests, and 79 documentation files, alongside deployment and tooling files. The existing application already contains substantial research, four-family organization, candidate evidence, scientific evaluation, calendar, paper-trading, and advisory integration boundaries. This program is therefore a controlled completion and integration effort, not a greenfield rewrite.

The current application entrypoint app/main.py is approximately 268 KB, so modularization should be incremental and protected by the existing test suite. The current README/readiness contract identifies unresolved blockers including vendor-verified licensed market data, verified external news/macro/cross-asset feeds, independently verified external AI/specialist execution, repository isolation from ELIA, and real-market/external scientific validation. Existing SQLite registries must remain intact until migration to PostgreSQL is planned, tested, and restore-verified. PostgreSQL and Redis installation alone does not mean the application has migrated to them.

Every work package must first classify existing components as REUSE, EXTEND, REPAIR, or DEFER. No broad deletion or replacement is permitted.

## 2. Runtime layers

### Presentation
- Android-first client and responsive web shell.
- API-only access; never connect the UI directly to PostgreSQL, Redis, broker APIs, or Ollama.
- UI states derive from authoritative API responses and the decision ledger.

### API and policy
- Authenticated API gateway, role-based authorization, request validation, rate limiting, and audit context.
- Chief Decision Service is the only service allowed to change a candidate to approved or rejected.
- AI Advisory Interface accepts bounded prompts and emits validated advisory objects; it has no signal publication or execution permissions.

### Domain modules
- market_data: adapters, symbol mapping, normalization, quality and freshness.
- calendar: holidays, sessions, early closes, event windows, source provenance.
- market_research: structure, microstructure, liquidity, volatility, regime and cross-market research.
- signal_families: separate SCALP, SWING, MULTI_DAY, FUTURE_TURNING_POINT strategies and manager state.
- chief_governance: inbox, decision policy, approvals and immutable decision log.
- invention_lab: tool proposals, offline evaluation, evidence and Chief submission.
- paper_trading: simulated account, positions, fills, costs and performance.
- evaluation: chronological backtests, OOS metrics, calibration and audit reports.
- reporting: family reports, AI advisory reports, nightly Chief audit and weekly quality review.

### Persistence
- PostgreSQL for durable relational state and append-only decision/audit records.
- Redis for cache, short-lived coordination and queues only; no unique source of truth.
- Raw market data storage is a separately selected backend after retention, licensing, and capacity review.
- SQLite databases remain intact until a separately approved and tested migration plan is complete.

## 3. Core domain records

All records require stable IDs, created/updated timestamps in UTC, source/version provenance, and explicit status.

- instrument: canonical symbol, asset class, contract metadata, pip/tick size, lot size, quote currency.
- market_observation: source, instrument, bid/ask/last, event time, receive time, timezone, quality, freshness.
- calendar_event: jurisdiction, event, impact, scheduled time, timezone, source, update time.
- market_session: center, open/close, holiday/early-close status, liquidity state.
- research_run: dataset version, code SHA, model/parameter versions, start/end time, evidence references.
- signal_candidate: family, side, pair, horizon, entry/zone, invalidation, stop, targets, confidence, rationale, source IDs, costs, state.
- chief_decision: candidate ID, approver, decision, reason, evidence SHA, authenticated approval reference.
- tool_proposal: owner family, hypothesis, method, offline test, limitations, Chief decision.
- paper_account, paper_order, paper_fill, paper_position: simulation-only entities with explicit SIMULATED environment.
- evaluation_run: split dates, OOS metrics, costs, leakage checks, code/data/model hashes.
- audit_event: append-only actor, role, action, object, source SHA, evidence digest, UTC time.

## 4. Signal lifecycle

DETECTED -> CANDIDATE -> optional AI_ADVISORY -> CHIEF_INBOX -> APPROVED or REJECTED.

Approved candidates may enter ACTIVE_SIMULATION in the paper-trading subsystem. Simulation can terminate as TP_REACHED, SL_REACHED, INVALIDATED, or EXPIRED. AI advisory is optional and non-authoritative. No candidate becomes externally published or broker-executable through this lifecycle.

## 5. Data and freshness contract

Every provider adapter must return:
- canonical instrument ID and raw provider symbol;
- bid/ask/last and source-defined units;
- event timestamp and receive timestamp;
- timezone/UTC normalization;
- source ID, provider response ID if available, and licensing metadata;
- freshness duration and quality flags;
- error class and retryability.

Reject negative spreads, impossible timestamps, malformed quotes, stale observations, and unknown symbols. Never silently substitute a different provider. A fallback is allowed only if explicitly configured, separately labelled, and quality-checked.

Calendar records preserve original timezone and UTC timestamp. Session state distinguishes open, closed, holiday, early close, reduced-liquidity, and unknown.

## 6. AI advisory contract

Input includes only the bounded research package relevant to the question, with timestamps and evidence IDs. Output schema:
- recommendation: text and typed proposal;
- evidence: source IDs and exact observation IDs;
- counter_evidence: evidence against the recommendation;
- uncertainty: numeric or categorical with calibration metadata;
- limitations: explicit;
- model_id, prompt_version, source_sha, generated_at;
- authority: fixed value ADVISORY_ONLY.

Reject output with missing evidence, unsupported source references, invalid schema, stale data, or model identity mismatch. No model output may call external tools, write databases, modify source, publish a signal, or approve a decision.

## 7. Security and isolation boundaries

- Factory worker runs in a disposable checkout under a dedicated unprivileged identity/container.
- No broker credentials, production API tokens, runtime environment files, or ELIA files are mounted into the build workspace.
- No write-capable GitHub token is available to the model process.
- File access is restricted to the approved IMI repository subtree and a bounded output directory.
- Tool allowlist and explicit denial of shell/network/privileged operations unless a separately reviewed operation requires them.
- Build artifacts are scanned, checksummed, and uploaded separately from the production runtime.
- Chief approvals use authenticated owner events and exact evidence hashes.
- Logs redact secrets and personal data.

## 8. Deployment topology and resource policy

The initial VPS is resource constrained. Start with a modular monolith, PostgreSQL, Redis, existing observability, and CPU-bound model inference only where measured. Avoid enabling high-cost or high-frequency research by default. Schedule heavy model evaluation weekly; Chief's nightly audit should be lightweight and based on already available records. Do not restart production services as part of a build job.

## 9. Required architecture decisions before implementation

1. Confirm exact market-data provider terms, coverage, latency, and historical depth.
2. Select durable raw-data storage after volume and retention estimation.
3. Define instrument metadata source and broker-independent contract model.
4. Define auth model and user/Chief identity lifecycle.
5. Define API versioning and event delivery contract.
6. Define migration approach from current SQLite stores without data loss.
7. Benchmark CPU/RAM for model inference and research workloads.
8. Define the isolated coding worker and output handoff before any agent can modify code.
9. Define release signing and artifact retention.
10. Obtain authenticated Chief approval for this architecture SHA before implementation.

## 10. Architecture completion checklist

- [ ] Component boundaries and API contracts reviewed.
- [ ] Threat model and trust boundaries reviewed.
- [ ] Data lineage and freshness contract approved.
- [ ] Database schema and migration/rollback plan reviewed.
- [ ] VPS resource budget benchmarked.
- [ ] UI information architecture approved.
- [ ] Build executor isolation independently proven.
- [ ] Chief architecture approval recorded against exact document SHA.
