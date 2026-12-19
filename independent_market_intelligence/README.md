# Independent Market Intelligence — Autonomous Quantitative Research Lab

Standalone application on its own branch and under `independent_market_intelligence/`. It does not change ELIA QUANT, ELIA98, or Railway.

## Run locally
Python 3.11+:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`; API docs: `/docs`. Run tests from this directory with `pytest -q`.

## Current research capabilities
- Four isolated baseline families: SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT.
- Default market-data provider is disabled. Missing data returns WAIT/NO_DATA; no prices are fabricated.
- Six deterministic specialist review roles are implemented as rule-based checks, not six external AI models.
- `POST /api/research/run`: runs the four-family shadow cycle.
- `POST /api/research/snapshots`: validates and stores an immutable historical market snapshot in SQLite, with a SHA-256 checksum, provenance metadata, strict OHLC/timestamp checks, a 20 MiB payload cap and an idempotent snapshot ID.
- `GET /api/research/snapshots` and `GET /api/research/snapshots/{snapshot_id}`: list or retrieve stored snapshots; retrieval re-verifies the checksum.
- `POST /api/research/snapshots/{snapshot_id}/evaluate`: runs all four cost-aware walk-forward experiments against the stored, checksum-verified snapshot; persists results in SQLite.
- `POST /api/research/evaluate`: compatibility endpoint for direct, supplied historical snapshots; persists results in SQLite.
- `GET /api/research/experiments`: lists saved experiments.
- `GET /api/audit/latest`: reports signal outcomes and experiment status.
- The 22:30 Berlin job evaluates each newly stored snapshot once across all four families, then runs the daily audit and autonomous review planner. Nightly snapshot evaluation is skipped closed unless all four explicit cost settings (`IMI_SPREAD_BPS`, `IMI_COMMISSION_BPS`, `IMI_SLIPPAGE_BPS`, `IMI_SWAP_BPS`) are configured; it never invents transaction costs. It creates one isolated research proposal per family based on observed TP/SL outcomes or missing evidence, and deduplicates the daily report. It never changes or deploys a strategy.
- Family holding periods in the current research baseline are 1, 3, 12 and 3 input bars respectively. These are experimental defaults, not established optimal horizons. Supply the intended timeframe and do not compare results across different timeframes without normalization.
- The evaluator uses sequential expanding training windows, family-specific holding periods (1/3/12/3 bars), and non-overlapping out-of-sample trades. It reports gross/net returns, estimated costs, descriptive win rate, profit factor, drawdown and a Newey-West-style screening statistic. The statistic is a screening heuristic, not a formal proof or fully multiple-testing-adjusted inference.
- Synthetic/test/demo source labels are explicitly blocked from passing the data-sufficiency gate. Synthetic data is used only in unit tests.

## Transaction costs and evidence
The stored-snapshot walk-forward API requires all four cost components in basis points: `spread_bps`, `commission_bps`, `slippage_bps`, and `swap_bps`. These are summed and charged per round-trip research trade. If the supplied cost model does not reflect the intended instrument, broker, direction and holding period, the economic result is not meaningful.

Five gates are fail-closed: mathematical validity, statistical screen, data sufficiency, temporal/OOS evidence and net economic validity. A positive experiment is still marked pending independent review; there is no automated promotion or live method replacement.

## Snapshot integrity and provenance
Snapshot IDs are immutable: resubmitting identical content is idempotent, while reusing an ID for different content returns a conflict. The checksum covers the normalized provenance and full candle payload. Snapshot storage does not prove that a provider is authentic or licensed; independent source verification, licensing and freshness checks remain a separate required step. A stored snapshot is evidence material, not proof of market-data quality.

## Security and operational boundaries
- Local development is open by default. Before network exposure set `IMI_ENV=production` and a strong `IMI_API_TOKEN`; API calls then require `Authorization: Bearer <token>`.
- No broker connection, order endpoint, or live execution exists.
- No live data provider is configured. Provider integration requires independent source licensing, timestamp/data-quality checks and credentials.
- `IMI_ENABLE_SCHEDULER=true` enables the 22:30 `Europe/Berlin` daily cycle. Set `IMI_SPREAD_BPS`, `IMI_COMMISSION_BPS`, `IMI_SLIPPAGE_BPS` and `IMI_SWAP_BPS` explicitly to enable nightly stored-snapshot evaluation; otherwise that stage records a skip reason. JSON reports are written under `data/audits/`.
- The current system can run bounded parameter-grid experiments on user-supplied historical data. It does not yet autonomously write arbitrary new source code, train deep learning models, allocate cloud supercomputers, or replace a strategy. Those capabilities need a secured sandbox, compute budget, reproducible dataset registry, formal statistical controls, independent review and rollback.
- No win-rate, accuracy, or profitability claim is made. Synthetic data is used only in unit tests and is never a market feed.

## Isolation
All work is on `independent-market-intelligence/autonomy-six-specialists-v1` in a dedicated subdirectory. Do not merge to `main` or deploy until CI passes, provider/data licensing is reviewed and the research process receives an independent audit.


## Six-specialist research council and bounded compute

- `POST /api/research/specialists/review` runs six separate, deterministic evidence reviewers: Data Steward, Quant Statistician, Microstructure Researcher, Signal Engineer, Risk & Execution Reviewer, and Adversarial Auditor.
- Missing provenance, licensing, checksum, causal-feature, multiplicity, untouched-holdout, or verified transaction-cost evidence blocks the relevant reviewer. A unanimous pass only permits independent human review. Promotion and trading remain disabled.
- These six reviewers are transparent rule-based checks, not six external AI models.
- `app/research/compute_fabric.py` provides a bounded local process pool for trusted research functions. It is capped at 16 workers and 100 tasks per batch. It is not a cloud supercomputer or distributed cluster; no cloud compute is provisioned.
- The six-reviewer API is an evidence gate, not a substitute for independent scientific review or formal statistical validation.


### Family-specific timeframe snapshots (shadow research)

- `POST /api/research/central-brain/family-timeframes` accepts `family_snapshots` keyed by family, then symbol, plus a matching `snapshot_metadata` object with the same family/symbol keys.
- Each supplied family/symbol must include at least 60 chronologically ordered candles and explicit `data_source`, `data_version`, `timeframe`, `source_timestamp` and `snapshot_id` metadata. The source timestamp must match that snapshot's latest candle within one second.
- Each family is analyzed only from its own candle snapshot. Macro/news/microstructure `specialist_inputs` are also nested by family and symbol; external evidence from another family is not reused.
- Optional `dxy_snapshots` are nested by family as `{ "FAMILY": { "candles": [...], "metadata": { "symbol": "DXY", "data_source": "...", "data_version": "...", "timeframe": "...", "source_timestamp": "...", "snapshot_id": "..." } } }`. DXY must use the same timeframe and exactly the same candle timestamps as every pair snapshot in that family; no interpolation, forward-fill or timestamp shifting is allowed.
- The final arbiter exposes DXY as `dxy_context` only. It is explicitly non-voting and cannot hard-veto a family. Missing DXY remains `EVIDENCE_PENDING`; source authentication and license verification are still `NOT_PERFORMED` until independently reviewed.
- The family horizon is normalized against that family's timeframe. Missing families are omitted rather than filled from another timeframe. This endpoint is an analysis-only shadow path; it does not persist forecasts, deliver signals, promote methods or execute trades.
- Example request shape:

```json
{
  "family_snapshots": {
    "SCALP": {"EURUSD": [{"timestamp": "2026-12-19T10:00:00Z", "open": 1.08, "high": 1.081, "low": 1.079, "close": 1.0805}]},
    "MULTI_DAY": {"EURUSD": [{"timestamp": "2026-12-19T10:00:00Z", "open": 1.08, "high": 1.081, "low": 1.079, "close": 1.0805}]}
  },
  "snapshot_metadata": {
    "SCALP": {"EURUSD": {"data_source": "provider", "data_version": "v1", "timeframe": "M5", "source_timestamp": "2026-12-19T10:00:00Z", "snapshot_id": "scalp-snapshot-id"}},
    "MULTI_DAY": {"EURUSD": {"data_source": "provider", "data_version": "v1", "timeframe": "H1", "source_timestamp": "2026-12-19T10:00:00Z", "snapshot_id": "multi-day-snapshot-id"}}
  }
}
```

The example is a schema illustration only; production requests must provide complete real candle histories and independently reviewed source provenance. The timestamp check does not authenticate a provider or prove licensing.


## Adaptive central brain (research milestone)

The isolated `app/research/central_brain.py` module adds a first, transparent central-arbitration layer:
- Analyzes EURUSD, GBPUSD and USDJPY snapshots independently when supplied; missing pairs are not fabricated.
- Classifies market context by volatility/trend/range/transition and DST-aware Asia/London/New York session windows.
- Maintains separate SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT assessments per symbol.
- Applies a quality floor and ranks candidates up to a caller-supplied budget. It never forces a signal to meet a quantity target and does not let one weak family disable the others.
- Produces ATR-bounded central/upside/downside path scenarios and an invalidation band. These are explicitly unvalidated research geometry, not a price forecast or calibrated probability.
- Shared USD context across the three pairs is reported as context only; it is not a hard veto.
- API: `POST /api/research/central-brain` with `{"snapshots":{"EURUSD":[...],"GBPUSD":[...],"USDJPY":[...]}, "max_candidates":12}`.

Important limitations:
- The evidence score is not a probability and is not calibrated.
- Session windows are research labels; instrument liquidity and broker sessions still require validation.
- The current central brain is deterministic research code, not an autonomous foundation model or a live-feed system.
- Its ATR scenario path must pass historical path-error, turning-point timing, calibration and economic-cost validation before operational use.
- No live data, trade execution, or automatic strategy promotion has been enabled.


## Adaptive behavior layer and six market specialists

The central-brain research path now adds:
- Market behavior labels for directional impulse, range compression, choppy rotation, wick rejection, expansion with rejection, and mixed transition.
- Volatility ratio, ATR-normalized trend strength, directional efficiency, range expansion, wick rejection, momentum shift and a bounded market-stress proxy.
- Family-specific scoring adjustments and a higher evidence threshold in high-stress conditions. The system never lowers the evidence floor merely to fill a signal quota.
- Six separate market-domain reports: price structure, macroeconomics, news/events, liquidity/microstructure, quantitative statistics, and adaptive market behavior.
- Missing macro, news or liquidity inputs explicitly abstain as `EVIDENCE_PENDING`; externally supplied inputs remain `INPUTS_PRESENT_UNVERIFIED` until provider identity, freshness, licensing and data integrity are independently verified.
- Optional API input shape: `specialist_inputs` keyed by symbol, with `macro`, `news`, and `microstructure` records. These reports do not hard-veto other families and are not represented as a live feed.

These are transparent research heuristics, not human-like emotional intelligence, external AI agents, calibrated forecasts or evidence of improved win rate. Session and behavior effects must be validated separately by pair, family, timeframe and session using untouched out-of-sample data before operational use.


## Bounded research invention lab

The central brain now calls `app/research/invention_lab.py` to propose falsifiable research hypotheses from observed compression, expansion/rejection, directional impulse, session overlap and cross-pair USD context. Proposal families include compression breakouts, failed-expansion reversals, liquidity-sweep/reclaim proxies, trend-pullback re-entry, volatility-normalized trend continuation and cross-pair confirmation.

Every proposal includes a trigger hypothesis, invalidation hypothesis and a validation plan. All are marked `HYPOTHESIS_ONLY` and `NOT_ELIGIBLE`; the invention lab does not write arbitrary executable strategy code, change family engines, lower acceptance gates, or enable trading. Hypotheses must pass all five independent research gates and human review before any separate promotion decision.


### Persistent shadow performance memory

- `POST /api/research/performance-memory` appends validated closed-trade and rejected-candidate observations to an isolated SQLite ledger at `data/performance_memory.sqlite3`.
- `GET /api/research/performance-memory` returns summaries grouped strictly by family, symbol and session.
- Identical records are deduplicated by a SHA-256 identity; the ledger is append-only through this API.
- Accepted outcomes are WIN / LOSS / BREAKEVEN. Rejected candidates are recorded separately as REJECTED_TP / REJECTED_SL.
- A minimum sample of 100 accepted closed trades is required by default before a group can be considered for shadow review. Smaller groups remain descriptive only.
- Reports include Wilson 95% intervals, net-return summaries and rejected-to-TP/SL counts.
- This is not yet a broker/event ingestion pipeline: records must be supplied by a trusted caller and net returns must already include spread, commission, slippage and swap.
- No threshold changes, model promotion, signal execution or cross-family borrowing are permitted.


### Behavior-conditioned adaptive invention

- The central brain now emits an independent behavior-conditioned invention report for each supplied FX pair.
- Explainable OHLC proxies include compression/expansion, directional efficiency, wick rejection, close location and momentum shift. These are behavioral signatures, not direct measurements of market-maker intent, trader emotions, positioning or order flow.
- Research hypotheses branch across the four independent horizons: SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT. Examples include compression breakout confirmation, false-break reclaim, rejection plus momentum deceleration, trend pullback re-entry, trend-age decay and session-normalized momentum.
- Each proposal includes trigger and invalidation conditions, counter-hypotheses, required tests, five scientific gates, and explicit non-operational status.
- Behavior-conditioned future-path scenarios include continuation, failed-break/sweep-reclaim proxy, compression release and reversal-after-exhaustion. These are conditional path geometries, not market-maker intention claims or calibrated probability forecasts.
- The invention module does not execute generated code, alter live thresholds, promote strategies, or execute trades. Proposed ideas must pass chronological walk-forward, untouched OOS, multiple-testing correction, temporal stability and net-cost gates before any operational review.


## Forecast path outcome ledger (research-only)

The `app/research/forecast_outcome_ledger.py` module records immutable, timestamped
forecast snapshots (symbol, family, session, anchor, horizon, data provenance,
behavior context and scenario labels) and evaluates the realized OHLC path only
after the requested horizon has completed. Evaluation checks timezone-aware issue
time, strict chronological ordering and that all outcome bars are later than the
forecast. SQLite inserts are idempotent.

It reports terminal movement, a simple UP/DOWN/FLAT path label and maximum
favorable/adverse price excursions. It deliberately does **not** invent scenario
probabilities, Brier/log scores, market-maker intent, or net trading edge when
calibrated probabilities, order flow, executable prices and transaction costs
are unavailable. Forecast outcomes are research labels, not win-rate claims.
No automatic model change, threshold adjustment or operational promotion occurs.
Use `ForecastOutcomeLedger.add_forecast` at issue time and
`close_forecast` only after future horizon bars are complete.


### Error-driven hypothesis generation (not automatic adaptation)

Forecast snapshots may optionally include an explicit expected path direction
(`UP`, `DOWN`, or `FLAT`). When the completed horizon is evaluated, the ledger
records a directional hit/miss and a transparent error category. The read endpoint
then groups repeated errors strictly by family, symbol and session and emits
research leads (e.g. possible regime-transition lag, false-break confirmation
timing, or volatility-normalized path labels). A pattern count is only a
descriptive trigger; it is not a significance test, causal claim, or evidence of
profitability. Each proposal is `HYPOTHESIS_ONLY_NOT_VALIDATED`, requires chronological
holdout, walk-forward OOS and the five gates, and cannot alter any operational model.


## Forecast phase timing ledger (research-only)

`app/research/phase_timing_ledger.py` evaluates the first touch of explicit forecast target and invalidation levels, frozen at issue time. It records bar/time-to-touch and whether target or invalidation was touched first, neither, or only one. If both levels occur inside the same OHLC candle, it reports `AMBIGUOUS_SAME_OHLC_BAR` and `UNRESOLVABLE_FROM_OHLC` rather than guessing intrabar sequence. Levels must be valid relative to anchor and forecast direction; evaluation requires the complete horizon and strictly later chronological candles. This is a descriptive timing label, not a probability, trade result, or profitability claim. Operational updates remain disabled.


### Persistent forecast phase-timing ledger

- `POST /api/research/phase-timing/forecasts` stores an immutable forecast record with explicit issue-time anchor, expected direction, target/invalidation level(s), and completed evaluation horizon.
- `POST /api/research/phase-timing/evaluate` evaluates first-touch timing only after the full future OHLC horizon is available; `GET /api/research/phase-timing` returns the forecast and outcome ledger.
- Forecast IDs are idempotent for identical payloads and reject conflicting reuse. Outcomes are persisted once per forecast; repeat evaluation returns the saved result rather than silently recalculating it.
- SQLite storage is isolated at `data/phase_timing.sqlite3`. This ledger is descriptive only: probabilities, model updates, strategy promotion and trading remain disabled.
- Tests cover immutable/idempotent forecast registration, persistent one-time evaluation, unknown IDs and incomplete horizons.


### Expected target-arrival timing error (research-only)

Forecasts may optionally freeze `expected_target_touch_bar` (1-based within
`horizon_bars`) and `timing_tolerance_bars` at issue time. Completed path
evaluation reports actual-minus-expected timing error in bars and labels
`EARLY`, `ON_TIME_WITHIN_TOLERANCE`, or `LATE`. A target not touched within the
completed horizon is marked `NOT_EVALUABLE_TARGET_NOT_TOUCHED`, not assigned a
made-up error. Timing estimates are optional and must be recorded before future
bars are observed; no retrospective forecast edits, calibration claims, or
operational updates are enabled.


### Signal opportunity volume vs. quality monitor (research-only)

The central brain now reports every pair × family assessment before candidate
budget truncation, including session/regime/behavior, evidence margin, pass-floor
status and selected status. It separates genuinely low opportunity supply from
candidates omitted only because the caller's output budget was reached. It also
emits research-review triggers for low signal supply, high volume with weak
shadow outcomes, pair/family/session specialization and budget truncation.

This is deliberately not a quota generator: it never lowers the evidence floor,
forces a signal, or describes candidates as validated trades. Candidate supply
and quality must be audited together against immutable shadow outcomes and
untouched OOS data before any threshold/model adaptation.


### Closed forecast directional audit (research-only)

`app/research/directional_audit.py` summarizes completed forecast path labels
from the immutable forecast outcome ledger, grouped strictly by family, pair and
session. It reports scored sample count, directional hits/misses, descriptive
hit-rate, Wilson 95% uncertainty interval and recurring error categories.
Groups below the configured minimum sample (default 100, never below 30) remain
descriptive only; larger groups are eligible only for shadow research review.
The report is exposed at `GET /api/research/forecast-ledger/directional-audit`.

This is directional agreement with a future OHLC path label, **not trade win
rate, calibrated probability or net profitability**. It does not include entry,
stop/target execution or spread/commission/slippage/swap. It never changes
thresholds, updates models or enables operational promotion. Chronological
holdout, walk-forward replication, costs and independent scientific review remain
required.

The forecast ledger also preserves optional market regime and behavior labels as
they were observed at forecast issue time. The directional audit segments by
family, pair, session, regime and behavior, so outcomes from trending/impulse
conditions cannot be blended with ranging/choppy conditions. Missing legacy
labels remain `UNKNOWN`; they are not inferred from future candles.

### Context-isolated adaptive directional memory (research-only)

The endpoint `GET /api/research/adaptive-memory` derives a context-specific report
from the immutable closed forecast outcome ledger. It keeps family, pair, session,
issue-time timeframe, horizon length, market regime and market behavior in
separate groups. The forecast record freezes timeframe at issue time; legacy
records without that field remain `UNKNOWN`.

Each group reports directional hit/miss counts, descriptive directional hit rate
and a Wilson 95% uncertainty interval. Groups below the minimum sample remain
descriptive only. This report is **not trade win rate**: OHLC direction labels do
not represent executable entries, exits, stops, targets or net costs. It does not
write back to a model, alter thresholds, or promote a strategy. It is the
first read-only bridge from delayed forecast outcomes into context-aware
performance memory; actual specialist-level trade performance still requires
separately attributed, cost-adjusted closed trade records.



The adaptive memory also preserves the optional issue-time `specialist_id`
for the six registered market-domain specialists. Reports never blend one
specialist's directional forecasts into another's. Records without an attributed
specialist remain `UNKNOWN`; a specialist that abstains or supplies no directional
forecast is not scored as a hit or miss. This attribution is only valid when the
specialist actually emitted and registered its own directional view at issue time.


### Independent specialist forecast intake and abstention memory

- `POST /api/research/specialist-forecasts` accepts independently emitted specialist records. Each record must identify one registered specialist and provide `directional_view` as `BUY`, `SELL`, `NEUTRAL` or `UNKNOWN`.
- BUY/SELL are frozen as issue-time UP/DOWN forecast labels. NEUTRAL/UNKNOWN are persisted as abstentions and are never scored as directional hits or misses.
- Batch records are validated before persistence to prevent partial writes caused by an invalid record. Forecast IDs remain immutable and idempotent.
- The ledger preserves specialist identity, directional view, abstention status, issue-time context and input provenance through delayed outcome evaluation.
- `GET /api/research/adaptive-memory` reports specialist activity and descriptive abstention rates separately from directional hit rates, using the same isolated context dimensions.
- The intake endpoint does not manufacture specialist predictions from shared central-brain output. A caller must submit the actual independently emitted view; one record is attributed to one originating specialist only.
- These metrics describe forecast behavior, not trade profitability. They do not update weights, thresholds, models or operational selection. Promotion and execution remain disabled.


## Final evidence arbiter and four-family decision audit

`app/research/decision_engine.py` is the single final research decision owner for the four independent families. The central-brain response exposes one auditable disposition for every supplied symbol × family pair under `final_decision_engine`.

- Each family retains its own direction, evidence score, quality floor and disposition. A weak or conflicting family does not veto another family.
- The price-structure and quantitative specialist views are both derived from the same OHLC snapshot. The arbiter checks their consistency but deliberately does not count them as two independent votes.
- Adaptive behavior is context, not a directional vote. Missing macro, news and microstructure inputs remain explicit abstentions; unverified external inputs are never promoted to trusted directional confirmation.
- Outcomes are `RESEARCH_CANDIDATE`, `WATCHLIST`, `CONFLICT` or `WAIT`. A candidate is still a research hypothesis, not a validated trading signal.
- Every decision records evidence margin, context, specialist status, reasons, source-correlation policy and audit metadata. Evidence scores are not probabilities.
- Live signal delivery, broker routing, trade execution and automatic promotion remain disabled. No market-data provider or verified live event/news pipeline has been configured.

The arbiter is a transparent deterministic baseline. It is not yet a trained AI model, and the specialist reports are not six autonomous external agents. Tool/model switching and session-specific strategy adaptation must be learned from immutable outcomes, tested on chronological untouched data, corrected for multiple comparisons, and approved before any operational change.


## Session-conditioned tool self-audit

- `GET /api/research/session-tool-audit` compares only explicitly attributed, closed, accepted trades, grouped independently by family, symbol, session, issue-time regime and timeframe.
- Each observation must include `tool_id`, `closed_at` and net return after spread, commission, slippage and swap. Legacy records without tool attribution remain excluded and are counted transparently.
- Tool comparisons report sample count, net expectancy and Bonferroni-adjusted simultaneous Wilson intervals for win rate. Small samples remain ineligible for shadow review.
- A top candidate is only a request for chronological untouched-OOS replication and independent review. It does not switch tools, rewrite code, adjust thresholds or promote a model.
- The system can compare only tools that have actually produced attributed observations; it does not claim to invent or run a new scientific method automatically.


### Final arbiter owns the selected research candidates

The `final_decision_engine` is now the source of truth for the returned `selected_research_candidates`. The pre-arbitration family shortlist is retained separately as `pre_arbiter_research_candidates` for audit comparison. Candidate supply reports distinguish (1) passing the original family quality floor, (2) passing the final consistency arbiter, and (3) selection after the output budget. A candidate rejected or placed on watch by the final arbiter cannot appear in the selected list. This remains research-only; no signal is sent to a broker or external user.


### Final decision issuance and automatic self-audit ledger capture

- `POST /api/research/central-brain/issue` runs the final arbiter and atomically records one immutable forecast-ledger row for every supplied symbol × family decision, including WAIT/WATCHLIST abstentions. It requires per-symbol `data_source`, `data_version`, `timeframe`, `source_timestamp` and `snapshot_id` metadata.
- The latest candle timestamp must match the declared source timestamp, and the snapshot must fall within the caller-configured freshness limit (default 900 seconds). Missing, stale, future-dated or mismatched snapshots fail closed.
- The final decision is attributed to `IMI_FINAL_EVIDENCE_ARBITER`, never falsely to one of the six specialists. Adaptive memory groups decision-owner identity separately from specialist identity.
- BUY/SELL candidates freeze an UP/DOWN path label at issue time. WAIT/WATCHLIST/CONFLICT decisions are frozen as abstentions and are not scored as directional misses.
- Outcomes are evaluated only later through `POST /api/research/forecast-ledger/close` after the full future horizon is present. This enables self-audit of the final decision engine without look-ahead.
- The endpoint validates supplied metadata and timestamp consistency; it does not authenticate the provider, verify data licensing, or guarantee that the caller's source is genuine. Live signal delivery and trade execution remain disabled.


### Dedicated final-decision self-audit

- `GET /api/research/final-decision-audit` isolates only closed outcomes whose immutable `decision_owner` is `IMI_FINAL_EVIDENCE_ARBITER`. Specialist-originated outcomes are not mixed into this report.
- The central-brain response includes the same report as `final_decision_self_audit` for read-only context. It remains descriptive until minimum sample and uncertainty requirements are met.
- No outcome is scored before its full future horizon is closed. No self-audit report can autonomously alter the final arbiter, specialist weights, thresholds, or selected tool.


### Provisional external specialist calculations

When caller-supplied macro/news/microstructure records are present, the corresponding specialists now compute transparent provisional views:
- Macro compares base-minus-quote policy-rate and yield differentials and abstains when they are zero, invalid or divergent.
- News maps released HIGH/MEDIUM event surprise signs to base/quote currency direction, ignores future/unreleased events, and does not mix raw indicator magnitudes.
- Microstructure validates spread, tick volume, liquidity-state text and optional bounded order-flow imbalance; it abstains directionally when imbalance is absent or invalid.
- Every external view remains `INPUTS_PRESENT_UNVERIFIED` until provider identity, licensing, freshness, revisions and data integrity are independently verified. These views are contextual research evidence, not hard votes or trade instructions.


### Evidence provenance preflight (research-only)

- `POST /api/research/evidence/verify` checks caller-supplied evidence IDs, evidence type, provider/version, revision ID, timezone-aware observation/retrieval timestamps, freshness, release state and declared license metadata.
- Each record receives a deterministic SHA-256 checksum and explicit rejection reasons. Scheduled economic/news events, stale/future evidence, naive timestamps, duplicate IDs and non-finite JSON values are rejected.
- A provider allowlist match from `IMI_TRUSTED_PROVIDER_IDS` is only a metadata match; it is **not authentication**. Declared license status is also a claim, not legal verification.
- Every record remains `research_eligible=false`; this endpoint is a provenance preflight only. It does not ingest evidence into specialists, authenticate vendors, verify licensing, or activate live feeds. Trusted provider adapters and independent license review remain required.


### Immutable closed-execution ledger (research-only)

- `POST /api/research/execution-ledger` stores batches of closed execution-fill records in a separate append-only SQLite ledger; identical retries are idempotent and conflicting reuse of a trade ID is rejected.
- Each record links to a forecast ID and requires family, pair, session, direction, timezone-aware open/close times, entry/exit fill prices, quantity, execution venue, fill ID, data source, and all four cost components: spread, commission, slippage and swap.
- Gross return is calculated from direction and actual supplied fill prices; net return is calculated by subtracting all four declared costs. The caller cannot supply a replacement net return.
- TP/SL exits must include compatible frozen target/stop levels. Outcomes are derived from net return, not from a caller's WIN/LOSS label.
- `GET /api/research/execution-ledger` reports net win rate and net expectancy separately by family, pair and session. Groups below 100 closed fills remain descriptive only.
- The ledger does not connect to a broker, authenticate venue/fill IDs, verify costs, or prove that supplied fills are real. No signal delivery, execution, policy update or promotion is enabled.


### Provider adapters and live-data boundaries

- Twelve Data FX candle adapter: `TWELVEDATA_API_KEY`; supports EURUSD, GBPUSD, USDJPY and M1/M5/M15/M30/H1/H4/D1. It requests UTC candles, rejects malformed, non-monotonic, future-dated and stale snapshots, and persists accepted snapshots immutably. Freshness limits vary by timeframe.
- Finnhub calendar/news adapter: `FINNHUB_API_KEY`; exposes scheduled and released calendar context separately from published news. Missing impact remains UNKNOWN; no impact class or sentiment is invented.
- API routes: `GET /api/data/providers`, `GET /api/data/market-snapshot/{symbol}/{timeframe}`, `GET /api/data/economic-calendar?start=...&end=...`, and `GET /api/data/news`.
- Credentials are read from environment variables and are never returned by status endpoints. Provider status is configuration-only until a real request succeeds; this code does not independently verify vendor identity, data licensing, or contractual rights.
- Macro rates/yields and broker microstructure/order-flow have explicit provider interfaces but remain NOT_CONFIGURED. OHLC candles are not used to fabricate spread, depth, imbalance, or institutional flow.
- External calendar/news records remain context/provenance-only. Scheduled events are not released evidence, and no external record is injected into specialist decisions until source authentication, license review, normalization, and independent validation are completed.
- The Twelve Data API's intraday timestamps are requested with `timezone=UTC`; when its response omits an offset, the adapter interprets that provider-defined timestamp as UTC, not the machine's local timezone.


### Immutable hypothesis preregistration and final OOS holdout

- `POST /api/research/preregistration` freezes one hypothesis, family, source snapshot ID/checksum, parameter candidate grid, holdout fraction, four round-trip cost components, minimum OOS sample and multiple-testing correction family before evaluation.
- Preregistration requires at least 300 candles, matching immutable snapshot metadata, timezone-aware timestamps, a declared non-test/non-demo source label, and a bounded candidate grid. This is metadata validation, not independent vendor authentication.
- `POST /api/research/preregistration/{protocol_id}/run` selects one parameter set using development bars only, then evaluates that frozen choice once on the final chronological holdout. Repeated calls return the original immutable result; changed snapshots or protocol IDs cannot silently overwrite it.
- OOS metrics include net win rate, net expectancy, total net return, declared costs, passive long baseline, HAC t-statistic and approximate uncorrected p-value. The statistical result is a screening statistic, not a proof of edge.
- `GET /api/research/preregistration/correction/{correction_family_id}` applies Holm-Bonferroni across every preregistered hypothesis in that family, including hypotheses not yet run (counted conservatively with p=1). Approximate normal p-values and small-sample limitations are explicitly disclosed.
- A successful screen remains pending independent review. There is no model promotion, threshold update, live signal delivery or trade execution.


### Additional macro and microstructure adapters

- FRED macro observations use `FRED_API_KEY` and an explicit `IMI_MACRO_SERIES_MAP` JSON map. The code does not assume which series represents a currency's policy rate; each series ID, metric and unit must be verified and entered by the operator. Observation dates are not mislabeled as release timestamps.
- `GET /api/data/macro-rates?currencies=USD,EUR,GBP&start=...&end=...` returns only explicitly mapped series. Unmapped currencies are reported, not inferred.
- Broker/venue quotes use `IMI_BROKER_QUOTE_URL` and `IMI_BROKER_QUOTE_TOKEN`. The endpoint must return bid, ask and a timezone-aware timestamp; optional order-flow imbalance is accepted only when within [-1,1]. Stale, future-dated, inverted or malformed quotes are rejected.
- `GET /api/data/microstructure/{symbol}` computes spread from the supplied bid/ask. It does not derive order-book depth, liquidity or institutional flow from candles.
- `.env.example` documents variable names only; never commit real API keys. Provider configuration is not the same as a successful connection, vendor authentication, license clearance or research approval.


## Adaptive tool invention and session-specific challenger review

The research API now includes a bounded declarative tool composer. It generates versioned rule-graph hypotheses from an allow-list of standardized features; it does not generate arbitrary Python or execute trades.

- `POST /api/research/tool-invention` accepts `family`, `session`, `market_regime`, `available_features`, and optional `max_candidates`. It returns deterministic tool IDs, explicit buy/sell rule sets, required evidence gates and validation plans.
- `POST /api/research/tool-invention/evaluate` accepts one returned `spec` and a `features` object. The response is BUY/SELL/WAIT as a research-condition match only; `operational_signal=false` and execution remains disabled.
- Features are expected to be independently calculated and standardized upstream: EMA_ALIGNMENT, MOMENTUM_Z, ATR_PCT, RSI, RANGE_COMPRESSION, WICK_REJECTION, SESSION_VOLATILITY_PERCENTILE, DXY_RETURN_Z and SPREAD_BPS. Missing or non-finite features cause WAIT; OHLC candles are not silently treated as order-book or liquidity data.
- `GET /api/research/session-tool-audit` now includes `adaptive_challenger_research`. The challenger comparison requires explicit CHAMPION/CHALLENGER attribution, matched evaluation_case_id, identical source snapshot and chronological OOS fold, preregistration and snapshot references, minimum matched sample, positive improvement in every OOS fold, and Holm-adjusted one-sided paired sign testing.
- To retain those attribution fields, append the ordinary closed, net-of-cost observation through `POST /api/research/performance-memory` with the required existing fields plus: `tool_id`, `tool_role` (CHAMPION or CHALLENGER), `evaluation_case_id`, `oos_fold_id`, `is_oos=true`, `preregistration_id`, and `data_snapshot_id`. Each matched incumbent/challenger result must represent the same evaluation case, data snapshot and OOS fold.

All generated tools remain HYPOTHESIS_ONLY. A review candidate is not an approved replacement. There is no automatic strategy switch, parameter update, signal delivery, broker connection or trade execution. A separate independent approval and release process remains mandatory.


## One-number candidate screening: Tool Qualification Index (TQI)

Instead of requiring a separate large checklist for every invented hypothesis, the research lab now provides one repeatable composite score: `POST /api/research/tool-qualification-index`.

The TQI returns a 0–100 score with fixed, visible weights:
- Forecast skill / Brier improvement: 30%
- Net economic improvement over the incumbent: 25%
- Positive improvement across chronological OOS folds: 15%
- Probability calibration error: 15%
- Drawdown control: 10%
- Signal-coverage retention versus incumbent: 5%

The score is accompanied by hard evidence gates. A candidate cannot qualify if the OOS sample is below 100, costs are omitted, leakage/overlap has not been checked, preregistration or source snapshot is missing, net expectancy is non-positive, the challenger does not beat the incumbent economically, fewer than two thirds of OOS folds improve, Brier skill is not positive, or drawdown reaches 20%. Candidate and incumbent OOS trade counts are mandatory; the coverage component rewards retaining the incumbent signal supply up to parity, without imposing an arbitrary absolute signal-count target.

A score of 75 or higher with every hard gate passed means only `QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW`. It does not mean proven profitability, production approval, automatic tool switching, signal delivery or trade execution. Metrics must come from the same frozen candidate definition and a genuinely untouched chronological OOS evaluation; the API does not calculate those source metrics itself.


### Unified data-to-TQI evidence pipeline

- `POST /api/research/tool-evidence/evaluate` accepts a frozen, matched candidate/incumbent OOS ledger and **computes** Brier scores, 10-bin calibration error, per-trade net expectancy, chronological drawdown, fold improvements and coverage before calling the single TQI.
- Each observation must explicitly set `is_oos: true` and requires a unique event ID, issue/resolution timestamps, chronological fold ID, realized binary outcome, candidate/incumbent probabilities, active-trade flags, gross returns and all four explicit cost components (spread, commission, slippage, swap). Net returns are computed by subtracting those costs; callers cannot merely assert that costs were included.
- The evaluator requires 100–50,000 rows, at least two chronological folds, strictly non-overlapping outcome intervals, both tools trading in each fold, and immutable candidate/incumbent/preregistration/snapshot identifiers. Invalid or incomplete evidence is rejected with HTTP 422.
- Coverage is reported separately and contributes 5% through relative retention versus the incumbent, so severe signal-supply collapse is visible without rewarding quantity at the expense of economics. Abstentions are retained as zero-return matched observations for economic comparison, while expectancy is calculated over active trades.
- The computed TQI remains a **screening index**. A score of 75+ with every gate passed permits independent shadow review only. Statistical significance, data authenticity/licensing, untouched holdout review and human approval remain separate requirements. No automatic tool switch, operational signal generation or trade execution is enabled.
- Input rows must come from genuine frozen OOS evaluations. This endpoint checks schema, ordering, overlap and arithmetic; it cannot independently authenticate the provider or prove that the caller did not leak information into the candidate.


### Frozen-tool prequential walk-forward replay

- `POST /api/research/tool-replay/walk-forward` takes two frozen allow-listed DSL specs (candidate and incumbent), whose IDs are recomputed from their canonical rule graphs to reject post-registration edits, a preregistration ID, a data snapshot ID, and chronological OOS feature/outcome rows.
- At each row, the replay evaluates both DSL tools on that row's feature snapshot **before reading the realized return**. BUY/SELL/WAIT are research-only conditions. Gross returns are derived from the signed realized underlying return and each tool's direction; spread, commission, slippage and swap are then deducted by the evidence evaluator.
- Probability estimates are prequential: for each tool, the estimate of an up move is based only on previously resolved outcomes associated with that tool's same direction, with a neutral smoothed prior. The current row's outcome is added to calibration history only after both forecasts have been emitted. The first ten probability examples are returned as an audit trace.
- Every row must be explicitly OOS, have a unique event ID, non-overlapping timezone-aware issue/resolution timestamps, chronological contiguous fold IDs, all required finite features, a finite realized return (including flat outcomes) and all four non-negative cost fields. The evidence evaluator additionally requires at least 100 rows, two folds and both tools to trade in each fold.
- The replay does not fetch market data, infer missing costs, optimize thresholds, or authenticate the source snapshot. It requires a separate upstream data adapter and immutable feature/outcome ledger. The user or research operator must ensure the snapshot is licensed and truly unseen by candidate development.
- This replay currently evaluates the frozen DSL templates only; it is not a general-purpose strategy simulator and does not model intrabar stop/target ordering, partial fills, market impact, financing schedules or broker-specific execution. Until those execution details are represented in the outcome ledger, results are research estimates, not live-trading performance.
- TQI status remains a screening result only. Tool promotion, automatic switching, signal generation and trade execution remain disabled.


### Current replay boundary

The lab now has immutable snapshot storage, point-in-time feature extraction, frozen tool-comparison registration and one-shot OOS replay. The remaining real-data blockers are verified/licensed historical spread series, a DXY/USDX history provider, provider/source licensing confirmation and independently verified fill assumptions. Synthetic fixtures are test-only; no real-market TQI result is claimed yet.


### Point-in-time feature extraction

- `POST /api/research/features/timeline` reads an immutable stored candle snapshot by `snapshot_id` and returns one feature vector per candle close. The caller must explicitly declare `timestamp_semantics` as `BAR_OPEN` or `BAR_CLOSE`; BAR_OPEN timestamps are shifted by the declared snapshot timeframe before session classification and cross-asset alignment. Optional DXY context must reference a separately stored snapshot whose symbol is DXY/USDX.
- OHLC-derived features include EMA alignment normalized by ATR, five-bar momentum z-score, ATR percentage, RSI, range compression, signed wick rejection and rolling session-volatility percentile. Session labels use DST-aware London, New York and Tokyo clocks; weekends are labeled ROLLOVER_OR_QUIET.
- DXY return z-score is calculated only when DXY candle timestamps align exactly with the traded-pair candles. Spread is populated only from an explicitly supplied timestamp-keyed spread series accompanied by caller-provided source and snapshot identifiers. Spread timestamps must match the effective candle-close timestamps after the declared timestamp-semantics conversion. Missing external data stays `null`; it is never estimated from OHLC. Explicit malformed spread values are rejected rather than silently discarded.
- The feature extractor is point-in-time: the feature vector at a candle close uses no later candle. The endpoint returns per-feature availability and source snapshot provenance. Extraction is linear-time in candle count, and responses are bounded to the latest 5,000 rows by default (maximum 20,000; configurable with `limit`). Caller-supplied spread provenance is labeled unverified until independently checked.
- The current Twelve Data adapter supports selected FX pairs/timeframes but does not itself provide DXY or historical bid/ask spread. A licensed DXY feed and timestamped quote/spread history remain necessary for full cross-asset and microstructure research.

The reversal template's bearish rejection condition requires a negative signed wick-rejection value (upper-wick rejection); the bullish condition requires a positive value (lower-wick rejection). This polarity correction is covered by directional unit tests.


### One-shot tool comparison registry

- `POST /api/research/tool-comparisons/register` freezes candidate and incumbent DSL specs, their content-derived IDs, the immutable market snapshot checksum, session, timestamp semantics, OOS start index, horizon, fold count, spread source metadata and commission/slippage/swap assumptions.
- Registration rejects synthetic/demo/test sources, unapproved source-license status, mismatched candidate/incumbent family or session, modified DSL fingerprints, missing spread observations, insufficient session-matched OOS cases and incomplete provenance. Operator license approval requires a reference and remains an attestation, not an independent legal verification. The caller must attest that the locked OOS segment was not used during tool invention or selection.
- `POST /api/research/tool-comparisons/{comparison_id}/evaluate` rebuilds point-in-time features from the same immutable snapshot, forms each research condition at candle close, enters at the next candle open, exits at the frozen horizon close, and runs the prequential replay. It persists one result; subsequent requests return the existing immutable result rather than rerunning or retuning.
- The OOS boundary, candidate specs and cost assumptions cannot be changed after registration. Snapshot checksums are verified again at evaluation. DXY is optional but, when used, must be a separately stored DXY/USDX snapshot on the same timeframe.
- This remains a candle-proxy evaluation. Source authenticity/licensing, caller OOS attestation, exact bid/ask fill, intrabar stop/target ordering, broker execution and multiple-testing correction are not independently verified here. The result explicitly reports these limitations. A TQI pass is only eligibility for independent shadow review, never automatic promotion.


### Adaptive challenger multiplicity control

- `POST /api/research/session-tool-challengers` accepts the closed OOS observation batch plus optional `min_sample`, `min_folds` and `min_improvement_bps`. It returns per-context challenger evidence and a single batch-wide Holm adjustment; malformed, unmatched or insufficient evidence cannot authorize a switch.

- Challenger selection applies one Holm-Bonferroni correction across every observed `(family, symbol, session, regime, timeframe, tool)` comparison in the same analysis batch. The correction is not reset when the report changes session or market regime.
- Candidate/champion pairs are matched only when evaluation case, OOS fold, immutable snapshot ID and preregistration ID all agree. Mismatched provenance is excluded and counted.
- This batch correction cannot account for hypotheses that were planned but never supplied to the batch. Confirmatory inference must use a complete, immutable preregistered hypothesis family; the existing `/api/research/preregistration/correction/{correction_family_id}` audit includes registered-but-unrun protocols in its Holm family.
- All adaptive results remain review-only. A statistically screened challenger is not automatically selected, promoted, switched into a specialist, or allowed to issue signals or trades.


## Event-triggered two-machine research loop (bounded, research-only)

The detector, inventor and independent-evaluator feedback path are now connected as a finite event-driven workflow:

- POST /api/research/performance-memory appends closed outcomes, then automatically runs the deterministic Need Detector against the persisted ledger and records resulting need events.
- POST /api/research/need-detector runs a context-isolated diagnostic scan; GET /api/research/needs reads the append-only need-event history.
- POST /api/research/central-brain/issue also submits each current family/pair/session/regime/timeframe decision context to the Need Detector, so new market-analysis cycles can surface contexts that lack sufficient historical outcomes.
- POST /api/research/forecast-ledger/close also aggregates completed directional path misses by family/pair/session/regime/timeframe and feeds those descriptive errors to the Need Detector; it never converts them into a trading win-rate estimate.
- The Need Detector also flags low candidate-to-incumbent coverage retention, with minimum evidence-size checks, so aggressive filters that starve opportunity supply become a research question rather than an automatic quality improvement.
- POST /api/research/autonomous-cycle runs one bounded detector-to-inventor cycle. Per invocation it is capped at 20 needs and 2 candidates per need (40 proposals maximum). It does not recursively schedule itself.
- The inventor reuses tool_invention.py and its allow-listed declarative DSL. It does not emit arbitrary Python, shell, SQL or network code. Missing required features block a proposal.
- Every generated hypothesis is persisted immutably in the tool-hypothesis registry with its content fingerprint, source need, parent tool and evaluator-feedback lineage. GET /api/research/tool-hypotheses reads this history.
- POST /api/research/evaluator-feedback accepts one immutable evaluator verdict tied to a completed, frozen tool-comparison record and matching candidate/snapshot IDs. GET /api/research/evaluator-feedback reads the append-only feedback ledger.
- Accepted feedback requires the actual frozen comparison's TQI status to be QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW; this only queues an independent Shadow review.
- REVISE feedback can be routed through POST /api/research/evaluator-feedback/{feedback_id}/revision-proposals. A child hypothesis is emitted only when typed allow-listed requirements are present and a new DSL fingerprint can be created. Missing evidence blocks revision.
- REJECT feedback blocks exact previously rejected tool fingerprints from reinvention. It does not imply that every near-duplicate formulation has been scientifically ruled out.
- INSUFFICIENT_EVIDENCE records the named evidence gaps and does not relax sample or validation gates.

The workflow is event-triggered by outcome ingestion and explicit API calls; it is NOT yet a continuous market-feed polling service or a permanently running cloud agent. Caller-supplied diagnostic metrics, feature-availability declarations and reviewer independence remain caller-attested unless separately authenticated. The system does not autonomously evaluate new candidates, auto-select tools, promote methods, deliver signals or execute trades. Every child version requires a fresh preregistration and untouched chronological OOS evaluation.


### Snapshot-triggered market vigilance

- POST /api/research/snapshots still stores immutable snapshots as before. If the caller explicitly includes timestamp_semantics as BAR_OPEN or BAR_CLOSE, a single bounded research cycle is triggered after the checksum-verified snapshot is stored.
- The cycle derives its available feature set from the latest point-in-time row returned by market_feature_extractor.py. It does not trust or consume a caller-supplied available_features list.
- DXY/USDX snapshots are stored as auxiliary context and do not independently trigger pair invention. A DXY snapshot may be explicitly attached to a traded-pair snapshot only when its timeframe matches; DXY features remain unavailable at timestamps without exact alignment.
- Spread features are present only when an actual spread_bps field exists in the stored candle or a separately provenance-labelled spread series is supplied to the dedicated from-snapshot endpoint. OHLC is never used to estimate spread.
- If timestamp semantics are omitted, snapshot storage succeeds but automatic feature-driven research is explicitly skipped. No candle-open/close interpretation is guessed.
- The cycle writes immutable need events and hypothesis lineage records. It does not evaluate candidates, change thresholds, promote tools, deliver signals or trade.
- Snapshot checksum verification proves stored payload integrity, not provider authenticity, licensing, or economic validity. Those remain independent review requirements.


### Independent evaluator hand-off queue

- ACCEPT_FOR_SHADOW_REVIEW feedback is accepted only when the referenced immutable comparison has the exact TQI status QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW and the candidate and snapshot identities match the frozen protocol.
- A qualifying verdict is appended to the immutable queue exposed by GET /api/research/shadow-review-queue. The queue item retains the candidate DSL and references the frozen comparison and snapshot.
- Queue status is AWAITING_INDEPENDENT_SHADOW_REVIEW. It is a hand-off for a separate human review, not an automatic shadow deployment, tool selection, production approval or trade.
- Reviewer identity and independence are still caller-attested, not independently authenticated. A later review process must reproduce the evidence and independently verify source/license provenance, costs, leakage, temporal stability and multiple-testing controls.


### Closed-forecast error feedback into the inventor

- Closing a forecast through POST /api/research/forecast-ledger/close creates context-isolated diagnostics from immutable realized path outcomes and persists resulting research needs.
- On the next checksum-verified market snapshot for the same instrument, the snapshot-triggered cycle re-reads unresolved RESEARCH_NEEDED events and supplies only symbol-matched needs (and matching timeframe, or explicitly UNKNOWN timeframe) to the bounded inventor.
- The inventor still requires all need-specific features to be present in the new snapshot's latest point-in-time feature row. Missing features block that proposal; they are not inferred or filled.
- This closes the event chain from forecast issue → realized future path → diagnostic need → next matching market snapshot → bounded hypothesis proposal. It remains a research hypothesis workflow, not an automatic model update or signal generator.


### Independent shadow-review result stage

A candidate that passes the frozen TQI gate and is accepted by evaluator feedback is placed in the immutable independent shadow-review queue. The next review stage is now represented explicitly:

- POST /api/research/shadow-review-queue/{feedback_id}/reviews records a second-stage review only for a candidate already present in that queue.
- The reviewer must provide an independence attestation, a reasoned verdict and all seven evidence checks: frozen OOS reproduction, source/license, costs, calibration, temporal stability, multiple-testing review, and leakage/overlap.
- VERIFIED_FOR_EXTENDED_SHADOW is accepted only when every check is true and no evidence gap is declared. This status means the review record is complete; it does not authorize live shadow execution, signal delivery or production promotion.
- REVISE, REJECT and INSUFFICIENT_EVIDENCE remain distinct immutable outcomes. Missing evidence is recorded, not silently waived.
- GET /api/research/shadow-review-results returns the append-only review ledger. Duplicate review IDs are idempotent only when the content is identical; conflicting content is rejected.
- Reviewer identity and independence are still caller-attested, not cryptographically authenticated. Human review remains necessary; no automated reviewer is simulated.


- A second-stage REVISE verdict can be routed through POST /api/research/shadow-review-results/{review_id}/revision-proposals. It requires typed allow-listed feature requirements and a fresh stored development snapshot different from the frozen OOS snapshot. Symbol, timeframe and session must match the reviewed context. The new child remains a hypothesis and requires a new preregistration plus untouched OOS evidence.


### Live provider ingestion handoff

The actual Twelve Data endpoint GET /api/data/market-snapshot/{symbol}/{timeframe} now shares the same snapshot-triggered research path. It always stores the provider snapshot; research runs only when the caller explicitly supplies timestamp_semantics=BAR_OPEN or BAR_CLOSE. This avoids silently assuming whether the provider timestamp labels a bar open or close. An optional stored DXY/USDX snapshot is accepted only with the same timeframe. Provider authentication and licensing remain unverified, the fetched feed is not automatically considered research-eligible, and missing spread remains unavailable.


### Opt-in scheduled vigilance worker

A bounded background poller is available, but it is OFF by default. It starts only when the operator explicitly configures all prerequisites:

- IMI_ENABLE_RESEARCH_VIGILANCE=true
- TWELVEDATA_API_KEY is configured
- IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_STATUS=APPROVED_BY_OPERATOR
- IMI_RESEARCH_VIGILANCE_SOURCE_LICENSE_REFERENCE is provided
- IMI_RESEARCH_VIGILANCE_TIMESTAMP_SEMANTICS is explicitly BAR_OPEN or BAR_CLOSE

Optional controls: IMI_RESEARCH_VIGILANCE_INTERVAL_SECONDS (60–3600; default 300), IMI_RESEARCH_VIGILANCE_SYMBOLS (up to three of EURUSD, GBPUSD, USDJPY), IMI_RESEARCH_VIGILANCE_TIMEFRAME (default M5), and IMI_RESEARCH_VIGILANCE_OUTPUTSIZE (120–5000; default 500). IMI_RESEARCH_VIGILANCE_MAX_REQUESTS_PER_DAY sets the durable UTC-day provider-call budget (default 1000; maximum 10000).

Each tick fetches at most one snapshot per configured symbol, verifies and stores the immutable snapshot, skips an unchanged snapshot ID, then runs one bounded detector/inventor cycle. Failed symbols are recorded and retried only on the next scheduled tick. A single worker lock prevents overlapping ticks. The polling cursor and run history persist in research_vigilance.sqlite3. GET /api/research/vigilance/status reports whether the worker is active and its recent activity.

This worker does not poll DXY because no DXY provider adapter is configured; it reports that limitation rather than fabricating context. It does not evaluate candidates, run an automated reviewer, select tools, promote hypotheses, deliver signals or execute trades. Source-license approval is an operator attestation, not independent legal verification. Enabling this worker is a separate operator deployment/configuration action; it is not enabled by these code changes.


### Official agency release timestamp evidence

An isolated read-only release-feed adapter is available for source-reported publication timestamps. It polls official feeds for BLS CPI, Employment Situation and PPI; Federal Reserve monetary-policy releases; BEA releases; ECB press releases; and the ONS UK release calendar (GBP). The ONS adapter classifies each item independently from its title into CPI, employment, PPI, GDP or retail-sales families; the BEA feed is restricted to GDP titles and the ECB press feed to explicit monetary-policy/interest-rate titles. Unrelated or unknown items from these feeds are not assigned a generic family and cannot be matched. The feed URLs are declared in `OfficialReleaseFeedProvider.DEFAULT_FEEDS` and only HTTPS hosts on the BLS, Federal Reserve, BEA, ECB and ONS allowlist are accepted.

- `GET /api/data/official-releases?start=<ISO-8601>&end=<ISO-8601>` fetches official feed items and appends each provider's observations to the event ledger.
- `GET /api/data/economic-calendar/attested?start=<ISO-8601>&end=<ISO-8601>` joins Finnhub scheduled events to a unique official feed item only when event family, currency and publication-to-schedule distance match. Ambiguous or unknown matches are left unattested.
- Matching supports CPI, employment, PPI, retail sales, Fed monetary policy, ECB monetary policy and GDP/BEA event families, including GBP ONS titles. It does not infer economic impact; impact remains UNKNOWN unless supplied separately by the calendar provider.
- RSS `pubDate` and Atom `published` are accepted. Atom `updated` is deliberately not treated as original publication time. Items without a timezone-aware publication timestamp are skipped.
- Feed publication time is a timestamp reported by the official agency feed and captured at retrieval. It is not cryptographic proof of the precise public availability instant, nor a legal/source-license attestation. The API reports this limitation explicitly.
- Feed retrieval is opt-in per API request; no continuous poller is enabled. Provider failures do not turn scheduled events into confirmed releases.
- Official feed records and enriched calendar observations are stored append-only with their source IDs, revision IDs, retrieval time and provenance. Historical queries remain point-in-time.
- The configured official feeds cover the U.S., euro area and selected UK releases. The ONS RSS feed is a rolling latest-items feed, not a complete historical archive; it cannot backfill older UK releases. Coverage is limited to the ONS families recognized by explicit title rules. Bank of England monetary-policy RSS coverage has not been independently verified and is not configured. Missing GBP evidence must never be treated as evidence that no UK event occurred.
- All release evidence remains research context only. Specialist injection, automatic promotion, signal delivery and trade execution remain DISABLED.

The BLS states that its economic news releases appear on its homepage within seconds of official release time and maintains dedicated RSS feeds for CPI, employment and PPI. The ECB publishes official RSS feeds for press releases and statistical releases. The ONS release calendar exposes an RSS feed with item publication timestamps; those remain source-reported metadata rather than independently authenticated publication instants. These facts support using the feeds as source-attributed publication observations, but do not elevate them to cryptographic attestation or independent scientific validation.


### UK/GBP official publication-time evidence (ONS)

The official ONS release calendar feed is configured as a UK/GBP source using its published-only RSS view. The adapter reads only timezone-aware RSS `pubDate` values; it does not treat the scheduled release calendar itself as proof that an event has already been published. ONS feed items are classified individually and conservatively into CPI, employment, GDP, PPI or retail-sales families. Unrecognized titles and timestamps without a timezone are skipped rather than assigned a guessed family or publication time. UK GDP uses the existing generic GDP/BEA release-family key solely for cross-provider matching; it does not imply that BEA is the UK source. Retail sales has a separate family key.

The feed is a rolling calendar feed, not a complete historical archive. Its timestamp remains source-reported metadata captured at retrieval, not cryptographic proof of public availability. The ONS release practice policy states that market-sensitive releases are normally published at 07:00 and other releases at 09:30, but the adapter never substitutes these conventions for an item-level timestamp. GBP source/license status remains UNKNOWN pending explicit review. Specialist injection, operational promotion, signal delivery and trading remain DISABLED.


ONS source references: https://www.ons.gov.uk/releasecalendar?rss and https://www.ons.gov.uk/aboutus/transparencyandgovernance/releasepracticepolicy. The ONS calendar feed is used as a source-reported publication observation only; the adapter does not infer a release timestamp from the policy's usual publication schedule.


## Event-reaction research (descriptive only)

- `POST /api/research/event-reaction-study` measures post-publication price movement using an immutable stored market snapshot and official-release observations already recorded in the Event Observation Ledger. It does not fetch or silently append events during analysis.
- Required inputs: `snapshot_id`, timezone-aware `as_of`, `cost_components_bps` with exactly `spread`, `commission`, `slippage`, and `swap`, and a non-empty `cost_source`. Optional `horizons_bars` defaults to 1/3/6/12. Provider IDs, when supplied, must use the official-release feed namespace.
- The calculation requires explicit `BAR_CLOSE` timestamp semantics. Baseline is the last close strictly before publication; horizon 1 is the first actual close at/after publication. It never interpolates prices or synthesizes missing bars.
- Events are included only when publication provenance passes the existing validation contract and the event currency is one of the snapshot pair's currencies. Unmatched, invalid or insufficient-history events are excluded and counted.
- Output reports signed movement, absolute movement, absolute movement less caller-supplied round-trip costs, and the share of observations whose absolute movement exceeded those costs. This is not directional strategy PnL, not causal attribution, and not a forecast. Overlapping releases and simultaneous news can confound the observed move; no significance or confidence claim is made.
- The cost model is supplied by the caller, is not independently authenticated, and may vary by horizon. Swap is not assumed to be constant or transferable between holding periods.
- Promotion, specialist injection, signal delivery and trade execution remain DISABLED.

### Live official-feed smoke check

A separate manually triggered GitHub Actions workflow, `.github/workflows/imi-live-official-feed-smoke.yml`, performs read-only HTTPS/XML checks against each configured official feed and uploads a per-feed report. It does not write to the event ledger. A successful smoke check establishes only that the endpoint was reachable and its response parsed at that moment; it does not validate completeness, licensing, timestamp truth, historical coverage or scientific usefulness.
