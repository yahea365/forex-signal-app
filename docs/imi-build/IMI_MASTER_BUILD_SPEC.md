# IMI Master Build Specification

**Project:** Independent Market Intelligence (IMI)  
**Program ID:** IMI-MASTER-001  
**Baseline:** 1.0  
**Continuation tag:** AUTONOMOUS_IMI_CONTINUATION_2026-12-19  
**Status:** Authoritative build target; implementation must proceed through the Software Factory gates.

## 1. Mission and boundaries

Build an independent, research-led foreign-exchange market intelligence application. IMI is a separate product and code/data boundary. It must not import, alter, migrate, deploy, or otherwise affect ELIA QUANT, ELIA98, or YK65. Preserve existing components; additions are preferred over destructive replacement.

The product is signal and research oriented. Live trading, broker order execution, automatic signal publication, and production deployment are disabled unless separately authorized in a future explicit decision. Paper trading is permitted only as a simulation.

## 2. Governance and decision rights

- **Chief:** final decision authority for every published signal, newly proposed tool, architecture implementation gate, and release approval.
- **SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT:** four independent signal families. Each has a manager, distinct visual identity, specialist tools, independent analysis, evidence, and report.
- **AI advisory family:** The AI advisory family is a fifth advisory capability for all four signal families and the Chief. Qwen/Ollama integration is a future target but is currently PAUSED and must not be invoked. It may research, critique, and recommend; it cannot publish signals, approve tools, change code, trade, or overrule the Chief.
- **Popebot:** intended project manager and bounded executor only after its branch targeting, auto-merge-off, credential scope, and isolation are independently proven.
- **Independent QA:** verifies implementation and tests; cannot approve or merge.
- **ChatGPT:** architecture, technical direction, coordination, and review; no bypass of Chief approval.

Every consequential transition must be authenticated, append-only audited, tied to exact source SHA and evidence, and fail closed when evidence is missing or inconsistent.

## 3. Signal families and acceptance

Each family must generate its own candidates, confidence/evidence report, risk levels, and historical evaluation. A Chief decision is required before external publication.

### SCALP
- Short-horizon intraday opportunities with explicit entry/zone, invalidation/stop, TP1-TP3, spread and execution-cost awareness.
- Initial operational target: 15-20 qualified candidates per 14-day evaluation window; historical targets are not guarantees.
- Avoid artificial signal generation to meet quotas.

### SWING
- Multi-session setups with higher-timeframe context, invalidation, and event-risk analysis.
- Initial target: 1-3 qualified candidates per 14-day window.

### MULTI-DAY
- Longer-horizon directional setups with macro, positioning, volatility, and liquidity context.
- Initial target: approximately 1 qualified candidate per 14-day window.

### FUTURE TURNING POINT
- Reversal/inflection research: exhaustion, liquidity transitions, failed auctions, regime shifts, volatility compression/expansion, and evidence against the prevailing trend.
- Do not claim a turning point without independently testable evidence.

Targets are workload goals, not quotas. Never fabricate signals or win rates. Performance must be measured out-of-sample, net of spread, slippage, commissions, and realistic execution assumptions. The desired >70% win-rate objective is aspirational and must not be reported as achieved without sufficient verified evidence.

## 4. Market research and intelligence

Implement modular research capabilities with provenance, timestamp, timezone, freshness, and quality scores:

- Market anatomy and wave formation: price formation/discovery, market microstructure, order-flow imbalance, liquidity, adverse selection, dealer/market-maker behavior, and session effects.
- Volatility and dependence: GARCH/EGARCH, VAR and suitable multivariate models, Hawkes-process research where data supports it.
- Regime and structure analysis: trend/range transitions, volatility regimes, correlations, cross-asset context, support/resistance as testable hypotheses rather than unquestioned facts.
- Macro and event intelligence: central-bank decisions, rates, inflation, employment, economic releases, and news with source attribution.
- DXY and relevant cross-market context.
- Economic calendar and market holidays: at minimum US, UK, Eurozone/Germany, Japan, Australia, and Switzerland. Track closures, reduced liquidity, altered sessions, source, timezone, update time, and freshness. Suppress or downgrade signals during closures, stale data, and unreliable liquidity conditions.
- Data quality: no silent invalid-source fallback; isolate source timeouts; reject stale, malformed, or unverified prices.

## 5. Data and engineering architecture

Build as modular services with documented contracts, typed schemas, reproducible migrations, and observable failure states.

- PostgreSQL is the target durable relational store; Redis is for cache/queues where justified. Do not silently migrate or discard existing SQLite data. Plan and test migrations separately.
- Backups must be encrypted before off-host storage, have retention policy, and undergo restore tests. Encryption keys must not live beside the backups.
- Market data adapters must declare source, licensing/terms, timestamps, symbol mapping, update cadence, and fallback policy.
- Prefer the existing BiQuote public MT5-feed adapter as an explicitly labelled free-first shadow-research source when its runtime data-quality checks pass. It must not be represented as a licensed institutional feed. Do not restore Yahoo Finance or use silent provider fallbacks; each provider must be explicitly allowlisted and independently health-checked.
- Research pipelines must be replayable and version their data, parameters, models, and outputs.
- Add health checks, structured logs, metrics, tracing where useful, alerting, and audit trails.
- Security: least privilege, secret manager/environment injection, no secrets in logs/artifacts, restricted network exposure, dependency pinning, SBOM, vulnerability checks, and documented threat model.
- Design for the current VPS limits first; profile CPU/RAM/disk before enabling expensive models or high-frequency jobs.

## 6. User experience

Premium dark institutional Android-first interface; not a generic/basic Android theme. Use a coherent design system, accessible contrast, clear density, and responsive layouts.

Primary areas:
1. Chief Room: approval inbox, evidence, approve/reject, decision log.
2. Four family workspaces and independent reports.
3. AI Advisory Board: Qwen/Ollama recommendations clearly marked advisory.
4. Invention Lab: identify weaknesses, propose tools, evaluate them offline, then submit to Chief.
5. Evaluation Ledger: signal outcomes, costs, calibration, out-of-sample metrics, and audit history.
6. DXY, news, macro calendar, and market holidays.
7. Charts with M5/M15/H1/D1 views where supported by valid data.
8. Paper Trading: simulation only, initial balance $100 and 0.01-lot model assumptions, explicitly labelled simulated.

Navigation target: Command / Signals / Charts / News / Ledger. Signal cards show family, BUY/SELL or research-only status, pair, timestamp/timezone, entry/zone, stop/invalidation, TP1-TP3, source, confidence/evidence, and lifecycle status.

## 7. Paper trading and signal lifecycle

- Paper trading is isolated from broker credentials and live execution paths.
- Starting simulation assumptions: $100 virtual balance and 0.01 lot, with instrument-specific contract-size and pip-value configuration validated before calculation.
- Record signal creation, Chief decision, activation, invalidation, TP/SL events, expiry, spread/slippage assumptions, and final outcome.
- Never mix simulated and real performance.

## 8. Software Factory build and release contract

The factory must provide one authenticated command to start an IMI build campaign from this specification, then orchestrate these gated stages:

1. Intake: immutable request ID, scope IMI_ONLY, acceptance criteria.
2. Specification: split this master spec into bounded, testable work packages and dependencies.
3. Architecture: component diagrams, data contracts, threat model, migration plan, UI design system, and resource budget.
4. Chief implementation authorization: authenticated owner decision bound to architecture SHA.
5. Implementation: isolated temporary workspace and dedicated work branch; no access to ELIA paths or secrets; only approved task scope.
6. Independent engineering review: read-only, evidence-backed, exact-SHA review. Qwen is paused and must not be invoked or treated as a required gate; use the approved non-Qwen deterministic reviewer until separately reactivated.
7. Independent QA: deterministic unit/integration/security tests against the same exact SHA; test reports and artifact hashes.
8. Chief release decision: explicit authenticated approval tied to implementation SHA and review/QA evidence.
9. Delivery: versioned source bundle, release notes, deployment/runbook, migration/rollback instructions, SBOM, test evidence, and checksums. Deliver for human review; no automatic merge, production deployment, or live trading.

The executor must not accept arbitrary shell commands or arbitrary manifest paths. Prefer a small allowlist of typed operations, a disposable workspace, bounded file access, time/resource limits, network restrictions, and a complete command receipt. Any agent worker must prove safe target-branch control and auto-merge disabled before launch. If Popebot cannot meet those conditions, use a custom bounded executor; do not weaken safety gates to accommodate it.

## 9. Required delivery packages

- Source code and reproducible build instructions.
- Database schema/migrations and rollback plan.
- API and service contracts.
- Android-first UI implementation and design tokens.
- Data-source registry and quality/freshness policies.
- Four signal-family engines plus advisory AI interfaces.
- Chief approval workflow and immutable decision ledger.
- Economic calendar/holiday service.
- Research, backtesting, and evaluation framework.
- Paper-trading simulator.
- Monitoring, backups, security and operations runbooks.
- Test suites, coverage report, threat model, SBOM, and exact-SHA review/QA evidence.

## 10. Definition of done

IMI is not complete because a dashboard renders or a service starts. Completion requires:
- all required modules implemented and connected end-to-end;
- real, licensed/valid, time-stamped data sources with quality checks;
- reproducible research and honest out-of-sample evaluation;
- all four families independently operating under Chief governance;
- AI advisory separation enforced technically;
- no live-trading capability exposed;
- migrations, backups, restore, monitoring, and security checks tested;
- independent review and QA pass on the exact delivery SHA;
- complete documentation and reproducible handover bundle.

Any unmet criterion must be listed as a blocker; never label a partial prototype as complete.
