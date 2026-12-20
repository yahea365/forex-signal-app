# Autonomous Market Intelligence Engineer

## Purpose

The lab is organized around one chief decision engineer and independent specialist roles. The chief is the only arbitration authority. Specialist outputs are evidence and dissent, never votes or automatic vetoes.

The four independent research families are:

- SCALP
- SWING
- MULTI_DAY
- FUTURE_TURNING_POINT

Every family keeps its own hypotheses, evaluation history, session/regime attribution and evidence thresholds. No family borrows another family's performance.

## Research cycle

1. **Observe** — ingest checksum-verified, licensed market snapshots and point-in-time event/macro context. Missing data remains missing; no synthetic candles or invented events.
2. **Discover** — identify price, volatility, regime, liquidity, cross-asset and event conditions. Discovery scores are heuristics, not probabilities.
3. **Specialist review** — optionally call an operator-managed HTTPS AI gateway for data stewardship, trend structure, volatility, reversal, news, macro, cross-asset, microstructure, session, quantitative statistics, risk/execution and adversarial review.
4. **Invent** — generate bounded, falsifiable DSL hypotheses. Free-form model text is never executable.
5. **Evaluate** — use preregistered baselines, chronological purged walk-forward tests, untouched temporal holdouts, multiple-testing correction, independent date clusters and all-in transaction costs.
6. **Arbitrate** — the chief compares each family using verified evidence, net expectancy, uncertainty, drawdown and dissent. There is no majority vote and no forced signal quota.
7. **Learn** — retain accepted, rejected and inconclusive results; diagnose missing capabilities and propose new tools. Tool selection is exact to family, session, regime, event window and economic indicator type (for example CPI versus NFP) and remains research-only.

## High-impact economic releases

Scheduled event time and publication time are separate fields:

- `published_at` must be no later than the market snapshot's as-of timestamp.
- `scheduled_at` may be in the future, allowing pre-release analysis without look-ahead.
- Historical event analogs are eligible only if both their publication and outcome-observation timestamps are no later than the current as-of time.
- Pre-release analogs reconcile spread, commission, slippage and swap. They return descriptive analog frequencies and expectancy, never a calibrated probability.
- A high-impact event window does not impose a universal news veto. It adds a dedicated event-model and event-risk gate. Until event-specific evidence passes, the family remains WAIT in that window.

A genuinely predictive pre-release probability requires a licensed point-in-time history of event consensus, prior values/revisions, market features known before release, actual releases and post-release outcomes, plus untouched temporal validation and calibration. This data is not bundled or fabricated.

## AI specialist gateway

The optional gateway contract is:

- `POST {IMI_SPECIALIST_GATEWAY_URL}/v1/specialist/review`
- exact-host HTTPS egress allowlist required
- provider must be explicitly listed in `IMI_APPROVED_SPECIALIST_PROVIDERS`
- each role receives a server-built, checksum-bound manifest and derived non-price feature bundle, not raw candles or credentials
- responses must match the exact versioned specialist schema and the original request hash
- uncalibrated models must abstain from numeric confidence
- external outputs are append-only advisory evidence; contradiction is surfaced to the chief but does not become a vote

No external specialist provider is connected by default. Configure an independently reviewed gateway before enabling it.

## Tool invention and holiday policy

The inventor pauses on December 24–26 and January 1 in the configured research timezone. This pauses new hypothesis invention only. Market observation, stored-evidence evaluation, signal outcome audits and model-health review continue.

Operator controls:

- `IMI_INVENTOR_PAUSED=true` — force pause
- `IMI_INVENTOR_FORCE_ENABLED=true` — explicit override of calendar pause

## Nightly review

The scheduler runs nightly by default in `IMI_TIMEZONE` at `IMI_AUDIT_HOUR:IMI_AUDIT_MINUTE` (default 22:30 Europe/Berlin). Set `IMI_ENABLE_SCHEDULER=false` to disable it. It:

- re-evaluates eligible stored snapshots for all four families when all four cost components are configured;
- audits recorded signal outcomes by family and, when metadata exists, by session, regime, event context, economic indicator type and tool ID;
- diagnoses missing research capabilities;
- runs the inventor only when the research calendar permits;
- writes `data/audits/nightly_research_report.json` and `nightly_snapshot_evaluation.json`.

## Evidence and safety boundaries

- A code/CI pass proves software behavior, not predictive edge.
- No numeric profitability probability is accepted without a verified calibration artifact.
- A win rate is never considered alone; net expectancy, uncertainty, drawdown, stability and trade count matter.
- No strategy is promoted automatically.
- Signal creation, broker connection, order execution and production promotion remain disabled.
- A provider endpoint, licence, dataset, model, credentials and egress host must be configured and independently approved by the operator. This branch does not assume those exist.
- The lab remains isolated from ELIA QUANT, ELIA98, YK65 and Railway production services. Do not merge or deploy without separate approval.
