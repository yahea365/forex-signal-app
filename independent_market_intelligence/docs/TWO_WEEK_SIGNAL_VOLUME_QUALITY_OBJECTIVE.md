# IMI Two-Week Signal Volume and Quality Objective

**Objective window:** 2026-12-24 through 2027-01-07 (Europe/Berlin)

## Chief's measurable organization-wide target

The Chief issues this as an organization-wide directive to all four family managers (SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT). Each manager owns its daily volume/quality report and must document blockers and abstentions. The external AI advisor is a reviewer, not an approver.

- SCALP: 15–20 valid signal candidates per day.
- SWING: 1–3 valid signal candidates per day.
- MULTI_DAY: 1 valid signal candidate per day.
- FUTURE_TURNING_POINT: trend reversal / buy near structural bottoms / sell near structural tops when reversal conditions confirm; no artificial daily quota.
- Quality objective: >70% win rate, measured only on matured, deduplicated, out-of-sample signals after spread, commission, slippage and swap. Publish sample size, family, pair, horizon and unresolved outcomes.

This is a target, not a current measured result or a guarantee. A high-volume mandate must not suppress valid candidates without documented reason, and it must not force fabricated, weak-evidence, stale-data or excessive-risk signals merely to hit a quota. Report volume shortfall and causes separately from quality.

## Nightly and weekly improvement loop

At 22:30 Europe/Berlin, the scheduled reviewer should evaluate prior signals only when their outcome horizon has matured. Record WIN/LOSS/BREAKEVEN/PENDING, net result, time-to-target, source-data provenance, family, pair, horizon, strategy/tool/model versions, and all cost assumptions. Invalid and unresolved outcomes remain separate, not silently counted as wins or losses.

The nightly report ledger should send actual results, volume gaps, weak tools/models, data and execution blockers, and corrective proposals to the Chief Decision Engineer, all four family managers, and the configured external AI advisor. The advisor critiques and proposes; it cannot approve signals, tools, or its own inventions.

The weekly improvement office should investigate tools with adequate matured sample but below target win rate or non-positive net expectancy. Repair/recalibrate in sandbox; retire only after independent evidence; propose new indicators/models/scientific methods; evaluate provenance, leakage, out-of-sample robustness, transaction costs, reproducibility and failure modes; and record the Chief's decision. No automatic promotion or live execution.

## Deployment boundary

The objective definition and Android UI mandate are source changes only. They do not authorize a VPS runtime deployment, scheduler activation, external-AI spend, service restart, or database migration; those require a separate operator approval.

## Implementation honesty

`organization_objectives.py` stores the objective and calculates target-vs-actual status without claiming unverified quality. `nightly_signal_review.py` builds a report from supplied matured outcome records and detects weakness/volume gaps. These are report logic, not proof of a running scheduler or connected outcome store. The existing `nightly_evaluator.py` evaluates research snapshots/walk-forward experiments; it is not yet demonstrated to automatically evaluate last night's emitted signals and deliver the report to the Chief and external AI. Scheduler, persistent signal-outcome feed, report-ledger persistence, and configured AI delivery must be connected and verified before describing the loop as operational.
