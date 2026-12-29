# IMI Autonomous Quantitative Research Lab — Master Roadmap

> Governance and engineering target for the IMI program. This document does not assert that the targets are achieved, that strategies have an edge, or that signals are broker-executable. IMI is an independent research project and must remain isolated from ELIA QUANT, ELIA98 and YK65. Do not rename, merge, or reuse their application identities, packages, runtimes, credentials, or data.

## Executive mandate (14-day target)

The Chief assigns all departments a two-week improvement objective:
- 15–20 scalp opportunities/day
- 1–3 swing opportunities/day
- 1 multi-day opportunity/day
- Trend-reversal, buy-the-bottom / sell-the-top setups only after independently confirmed reversal conditions
- Win rate >70% and positive net expectancy after spread, slippage, commissions and funding

These are **stretch targets, not guarantees, production claims, or quotas**. Never manufacture signals, lower evidence thresholds, duplicate opportunities, or count unclosed/unresolved trades as wins to hit volume. Report target attainment separately from strategy validity. When the evidence does not support a signal, return WAIT / NO SETUP and explain why. High opportunity count and quality must be pursued together through broader candidate discovery, diversified setup families, regime-aware ranking, and strict but calibrated validation—not by weakening safety checks.

## Signal truth and lifecycle

Every displayed candidate must carry:
- Instrument, direction, setup family, horizon, generated/expiry timestamps, unique ID and strategy/model version
- Data provider, source snapshot ID, bid/ask, spread, quote timestamp, candle timeframe and whether candle is closed
- Entry convention (BUY uses ask; SELL uses bid), invalidation/stop, target levels, risk/reward and position-risk assumptions
- Evidence/features, confidence calibration version, independent confirmation and explicit blockers
- State: candidate → confirmed → active/expired/cancelled → outcome pending → win/loss/breakeven; preserve immutable audit events
- Status labels: LIVE DATA · UNVALIDATED EDGE; PAPER-TESTED; FORWARD-TESTED; BROKER-LIVE only after separately authorized integration and validation

No stale, incomplete, synthetic, look-ahead-contaminated, or unverified market input may produce an actionable BUY/SELL. Do not equate model confidence with probability of winning. Do not display a historical/backtest result as a live signal.

## Department architecture

1. **Market Data & Integrity** — provider adapters, normalized bid/ask, candle close verification, freshness thresholds per asset/timeframe, market-hours/calendar, outage and stale-feed alarms, source snapshots, provider redundancy only after reconciliation.
2. **Candidate Discovery** — high-recall scanners across instruments/timeframes/setup families; emit non-actionable candidates with reason codes; deduplicate correlated/near-identical setups.
3. **Quant Research** — trend/momentum, breakout/retest, pullback continuation, mean-reversion, volatility/regime, reversal confirmation and multi-timeframe confluence. Every method is versioned, reproducible and independently testable.
4. **Risk & Execution Reality** — spread/slippage/commission/funding models; ATR/structure stops; risk per trade, exposure/correlation caps, daily loss and drawdown kill-switch; no order execution in current scope.
5. **Signal Committee** — calibrated ranking, confirmation rules, conflict resolution and WAIT fallback. Separate high-recall candidate list from approved actionable signals.
6. **Backtest & Validation** — point-in-time data, no look-ahead/survivorship leakage, realistic costs, walk-forward/rolling windows, regime splits, benchmark and ablation; report sample size, uncertainty, drawdown, expectancy, profit factor, hit rate and coverage.
7. **Paper / Forward Test** — immutable timestamped signal log and outcome tracking; no strategy promotion based only on backtest.
8. **Nightly Evaluator** — data quality, signal counts by horizon/setup, outcome cohorts, false positives, missed opportunities, drift, model calibration, latency, failures, duplicate rates and cost sensitivity.
9. **Weekly Improvement Office** — rank defects by impact/confidence, create proposals/experiments, compare baseline vs challenger, recommend repair/disable/add method; never self-promote a model into production without approval and gates.
10. **Chief & External AI Advisor Briefing** — daily concise scorecard and weekly evidence pack with target vs actual, validated performance, uncertainty, risk, incidents, experiments, decisions needed and next actions.
11. **UI / Product Experience** — coherent design system, RTL Persian and English, desktop/tablet/mobile responsive layout, dark/light themes, keyboard/accessibility, high-density market dashboard, signal cards, watchlists, charts, filters, signal details, journal, analytics, evaluation reports, settings, provider health, audit trail and notifications. Every page includes loading, empty, stale, offline, error and permission states.
12. **Engineering & Operations** — API contracts, typed schemas, unit/integration/e2e tests, CI gates, security review, secrets management, migrations/backups, monitoring, logs/traces, alerting, staged releases and rollback.

## Signal-volume and quality strategy

- Use two-stage scanning: broad candidate discovery (high recall) then evidence/risk validation (precision).
- Increase opportunities through more instruments, session windows, strategy families and horizon-aware scans only after data coverage, correlation and transaction-cost tests.
- Measure candidate coverage, approved signals/day, unique setups, signal-to-noise, realized net expectancy and performance by regime/horizon.
- Never optimize only win rate: high hit rate with poor payoff can lose money. Core objective is positive net expectancy with controlled drawdown and adequate sample size.
- Treat >70% as an empirical hypothesis. Define sample minimum and confidence interval before making any claim; use out-of-sample and forward test. Publish both win rate and expectancy, not a single headline.
- Reversal signals require explicit confirmation (e.g. structure break/close, reclaim/retest, momentum/volatility confirmation, and invalidation level); a touch of support/resistance alone is not a reversal.

## 14-day execution sequence

### Days 1–2: Baseline, audit and data contracts
- Inventory app screens, backend routes, providers, engines, DB, CI and deploy configuration.
- Establish baseline tests and current signal/data coverage; record blockers and ownership.
- Freeze definitions of scalp/swing/multi-day, opportunity, win, loss, unresolved, costs and valid signal.
- Verify provider data in real deployment; freshness and closed-candle contracts; no synthetic fallbacks.
**Gate:** reproducible provider snapshot and passing contract/security tests.

### Days 3–4: UI foundation and observability
- Design tokens, typography, spacing, colors, RTL, reusable buttons/cards/tables/charts/forms/navigation.
- Build responsive dashboard shell and signal-card information hierarchy; show data timestamp and validation badge.
- Add health, error/loading/empty/stale states, structured logs and signal audit events.
**Gate:** critical screens usable on phone and desktop; accessibility/visual checks.

### Days 5–7: Candidate breadth and baseline quant
- Implement high-recall setup scanners and versioned method registry.
- Add candidate ranking, deduplication, multi-timeframe confirmation and explicit reason codes.
- Backtest cost-aware baseline; add walk-forward split, regime breakdown and benchmark.
**Gate:** reproducible tests, no look-ahead, and transparent candidate-to-approved funnel.

### Days 8–10: Risk, paper trading and lifecycle
- Add risk sizing/SL/TP logic, spread filters, exposure caps and kill-switch states.
- Persist signal lifecycle, snapshots, strategy version, outcomes and immutable event trail.
- Run paper tracking; calculate net expectancy, hit rate, drawdown and confidence intervals.
**Gate:** all displayed signals trace to valid data and strategy run; no broker execution.

### Days 11–12: Nightly evaluator and improvement office
- Nightly report: count/quality, outcomes, regime, stale data, error rates, drift, calibration, cost sensitivity and failed tests.
- Weekly report: defects ranked, tools/models evaluated, ablation evidence, proposals and rollback recommendation.
- Add controlled experiment registry; challenger models remain shadow/paper only until review.
**Gate:** report reproducible from database, alerts for missing/failed evaluation, human-readable chief/advisor briefing.

### Days 13–14: Integrated validation and controlled release
- Run regression, API, UI, security, provider outage, duplicate, stale-data, market-closed, risk-limit and rollback tests.
- Review target attainment vs validated results; identify honest gap to target and next experiment.
- Release only after owner review; deploy/merge/live trading require explicit authorization.
**Gate:** no unresolved critical defects; complete evidence pack; rollback tested.

## Autonomous self-improvement policy

Allowed automatically: inspect telemetry, run tests/backtests, diagnose, draft code/strategy proposals, compare shadow challengers, create reports and recommend changes.
Requires approval: merge/deploy, alter risk limits, promote a strategy to actionable signals, add paid/external providers, change credentials, enable broker execution, or change objective definitions.
Never allowed: hide losses, alter historical records, fabricate prices/outcomes, silently relax validation, self-approve promotion, or claim >70% without an adequately sized independent sample.

## Tooling shortlist and integration order

- **GitHub + CI (mandatory):** source of truth, reviewable PRs, branch protections, test/build/security checks.
- **Figma + Figma MCP (design system and screen specifications):** tokens, components, responsive screen states, design review; requires actual editable design file and access.
- **Figma Make / Subframe / Onlook (optional UI acceleration):** prototype/code generation only; generated code must be reviewed, integrated with existing stack and tested. Avoid multiple generators competing as source of truth.
- **Coding assistant (Copilot/ChatGPT coding agent):** small scoped issues, tests, code review, documented changes; no unattended production promotion.
- **Quant Python stack:** pandas/NumPy, vectorized research, scikit-learn where justified; optional specialized backtest engine after leakage/cost review. Keep production engine lean and deterministic.
- **Charts:** choose one maintained chart library compatible with current frontend; implement common chart wrapper and data contracts before adding many widgets.
- **Observability:** structured logs, metrics, traces and alerting; choose based on deployment/hosting and privacy constraints.
- **Workflow automation:** scheduled nightly evaluator and weekly report, with retry, idempotency, failure alerts and persisted run status.

Tool selection must follow repository stack, deployment constraints, licensing, privacy, budget and actual integration capability; tool installation alone does not improve strategy edge.

## Acceptance checklist

- [ ] No BUY/SELL without verified provider snapshot and fresh bid/ask
- [ ] Every signal has provenance, expiry, version, rationale, risk and lifecycle ID
- [ ] Candidate and actionable signal counts reported separately
- [ ] Scalp/swing/multi-day metrics segmented and definitions frozen
- [ ] Win rate, net expectancy, drawdown, sample size and uncertainty reported together
- [ ] Backtest uses costs and no look-ahead; walk-forward and forward test available
- [ ] Stale/offline/market-closed data returns WAIT and visible warning
- [ ] Nightly evaluation and weekly improvement report are persisted and alert on failure
- [ ] UI responsive, RTL, accessible, coherent and has all non-happy states
- [ ] CI includes unit, API contract, integration, UI and security checks
- [ ] No merge, deployment or live execution without explicit owner approval

## Current repository note

The repository README describes ELIA 98 as a separate read-only Android/PWA/API service and explicitly requires verified provider data and WAIT on invalid/unverified input. IMI is the research/governance objective in this roadmap; do not rename or conflate the product identity without owner decision. This roadmap is an implementation specification, not proof that any strategy currently meets the stated targets.
