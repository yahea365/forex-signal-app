# IMI organization governance contract

The IMI research organization is headed by the Chief Decision Engineer / Organization Director. The Chief has final authority over organizational signal approval, new tool adoption, corrective actions, and published research output. Family managers and AI advisers may recommend; they do not override the Chief.

## Four research departments

Each family owns its manager, scanner, analysis roles, indicator/model collection, setup logic, and family-specific risk plan:
- SCALP — short-horizon intraday research.
- SWING — multi-session setups.
- MULTI_DAY — several-day directional opportunities.
- FUTURE_TURNING_POINT — prospective structural reversal candidates; requires trigger and invalidation conditions.

Each family combines verified price structure and OHLC, multi-timeframe chart analysis, candlestick and wave analysis, technical-indicator confluence, macro/fundamental calendar, high-impact news, DXY/cross-asset context, data provenance, counterargument, and uncertainty. Unavailable sources are shown as unavailable, never fabricated.

## Approval chain

1. Analysts/scanners produce a research candidate with source snapshot and evidence references.
2. Family Manager checks setup logic, family mandate, risk/reward, stop/invalidation and up to three targets; approve, reject, or request evidence.
3. Manager-approved candidate goes to the Chief, who approves, rejects, or returns it for revision.
4. Only Chief-approved candidates can be labeled organization-approved. Research approval is not live-trading authorization; signal emission and broker execution remain disabled under current policy.

## Fifth AI department

External AI is a separate advisory research lane and consultation service to every family manager and the Chief. It may review charts, wave structure, news/macro, cross-asset context, candidate plans, assumptions, and dissent; it may propose four horizon-specific candidate types. It must return evidence, provider/model identity, as-of time, assumptions, and abstention/dissent. It is not independently calibrated merely because it is AI, and cannot issue the organization-approved signal, approve inventions, or hard-veto a family. Gateway remains disabled until operator-approved URL, secret token, provider allowlist, and outbound-host controls are configured.

## Detect → Invent → Evaluate → Approve → Adopt

Any family manager or the Chief can report a weakness. The need-detection office records it and a measurable requirement. The inventor lab proposes a tool/model/indicator or science method in an isolated sandbox. A separate invention evaluator tests correctness, provenance, leakage, robustness, cost-aware out-of-sample performance, reproducibility, and failure modes. The Chief decides whether to add a fully evidenced candidate to the family registry. No automatic promotion or unreviewed self-modification.

## Quality offices and records

- Nightly evaluator: 22:30 Europe/Berlin; reviews every family, evidence/data integrity, matured candidate outcomes, risk plans, errors, abstentions, tool health, and blockers. Writes a durable report and Chief-facing summary. No outcome is scored before its evaluation horizon completes.
- Weekly quality-improvement office: Sunday 20:00 Europe/Berlin; audits the whole organization, family comparison, invention/evaluation pipeline, AI governance, data quality, false positives, missed opportunities, risk and operational blockers. Writes a durable report and recommendations for Chief decisions.
- Chief decision log: corrections, acceptance/rejection, owner, rationale, evidence, and follow-up date are append-only and auditable.

## UI design

Premium command-center/building metaphor: Chief office and organization status; four department cards with managers and research health; AI advisory wing; signal approval pipeline; invention/evaluation lab; nightly and weekly report offices; immutable decision and signal audit ledgers. Every tile opens a real data/API view, labels research/shadow state, and never presents demo data as live market facts.

## Current implementation boundary

The typed governance contract and state-transition helper do not claim that external AI, licensed news, fully validated real-time market feeds, or production signal emission are connected. Existing readiness checks remain authoritative and fail closed.
