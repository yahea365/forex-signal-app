# Tool Specialization Registry — research architecture

**Component ID:** `TOOL-SPECIALIZATION-REGISTRY-001`  
**Status:** Implemented as a research-only registry and selector; not scientifically validated and not operationally enabled.

## Design rule

A tool has one stable base identity (for example, `TOOL-MOMENTUM-001`) and may have multiple independently evaluated specialization profiles. A profile describes the conditions under which the tool is intended to be evaluated; it does not itself establish that the tool works there.

Profiles can be scoped by:

- exact instrument symbol and/or an explicitly named currency-pair family;
- research family and horizon: SCALP, SWING, MULTI_DAY, FUTURE_TURNING_POINT;
- session: ASIA, LONDON, NEW_YORK, OVERLAP, OFF_HOURS;
- market regime: TRENDING, RANGING, HIGH_VOLATILITY, LOW_VOLATILITY, TRANSITION;
- event context: PRE_RELEASE, RELEASE, POST_RELEASE, NO_EVENT, UNKNOWN;
- event type (for example CPI or NFP), without transferring evidence between event types.

Use `ANY` only to describe a deliberately broad profile. Crucially, every evidence record remains bound to the exact observed context (symbol, pair-family labels, family, horizon, session, regime, event context and event type). A broad profile therefore cannot borrow London evidence for Asia, CPI evidence for NFP, or EURUSD evidence for GBPUSD.

## Identity and reuse

- Base tool identity is stable across profiles.
- Profile IDs are deterministic content-addressed identifiers derived from the tool ID and full scope.
- One base tool may have multiple profiles; several tools may compete for the same context.
- Profiles do not clone code or create a Cartesian product of every possible market dimension.
- Evidence is append-only, content-addressed and stores metadata/references only, not raw candles, prices, trades or returns. Exact replay is idempotent; the same source references cannot be relabelled with altered metrics for the same profile/context. Distinct OOS reports may be recorded separately, but their sample sizes are not pooled: selection compares each report independently.

## Selection and quality controls

A profile is eligible for research selection only when its exact-context evidence has the configured minimum effective OOS sample and independent date clusters, a positive net-expectancy lower confidence bound, verified inclusion of spread/commission/slippage/swap, untouched temporal holdout, multiplicity control, independent review and provenance review. These are screening conditions, not proof of profitability.

The selector returns all qualified tools in a context, ranked by profile specificity and evidence summary. It never removes the baseline, suppresses a candidate, emits a BUY/SELL signal, or authorizes deployment. Missing or weak specialist evidence means baseline research continues and the missing specialization is recorded; it does not mean the market opportunity is vetoed.

Caller-entered evidence remains `CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED`. The registry does not authenticate a vendor, verify a commercial data licence, replace the five scientific acceptance gates, or grant operational approval.

## Risk/exit specialization

The same profile model may be used for `RISK-EXIT-ENGINE-001` (for example, symbol/session/event/horizon-specific structural-stop and target research). A risk profile cannot move a stop away from the actual invalidation point to improve reward/risk. Position sizing and execution remain disabled until their separate monetary and broker-contract requirements are verified.

## Safety and change policy

This component is additive. Existing engines, scanners, adaptive-tool selector, specialist contracts, evidence ledgers and decision-council logic remain intact. No merge, deployment, live signal emission, broker connection or trading execution is authorized by this registry.
