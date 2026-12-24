# Independent Market Intelligence — Autonomous Quantitative Research Lab

## Single-Chief organization command structure

- One executive authority: `CHIEF-DECISION-ENGINEER-001`. The former supervisor role is now coordination-only and has no competing executive authority.
- Four independent horizon families: SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT. Each has a family manager, specialist roster, isolated evidence, timeframe profile and family-locked risk/exit policy.
- The fifth `INDEPENDENT_AI` family is an external-model advisory and four-horizon candidate lane. It advises the Chief and all four family managers; it has no automatic vote, veto, signal publication or broker authority. Provider connection remains disabled until the operator explicitly configures and allowlists it.
- Mandatory decision path: specialists and tools → family manager report → single Chief review → organization output only if all data, risk, cost and scientific gates pass.
- Mandatory invention path: need detection → inventor proposal → independent invention evaluator → independent OOS/scientific review → Chief approval → versioned family addition. No automatic tool/model promotion is allowed.
- Nightly organization evaluation is scheduled for 22:30 in `IMI_TIMEZONE` (default `Europe/Berlin`). Weekly process-quality evaluation is scheduled Sunday at 20:00. Both reports are persisted and escalated to the Chief inbox.
- Chief decisions are stored through an authenticated append-only SQLite ledger at `/api/research/organization/chief/decisions`; they cannot bypass scientific gates or enable trading.

**Important current boundary:** the organization chart, manager reports, advisory AI integration boundary, nightly/weekly ledgers and Chief decision ledger are research governance. This does not mean that the four families currently have validated profitable signal models or that the fifth external AI family is connected. Real-data rule-based signal plans remain unvalidated and broker execution remains disabled.

Standalone research application code under `independent_market_intelligence/`. **Repository isolation is not yet complete:** this folder and its branch still live inside `yahea365/forex-signal-app`, rather than a separate GitHub repository. The code changes are scoped to this folder and its dedicated CI workflow; no ELIA QUANT or ELIA98 application files or Railway services are changed. Do not merge or deploy this branch.

## Operational readiness check

- `GET /api/operations/readiness` reports a fail-closed checklist for deployment readiness.
- It reports whether production mode, a strong API token, a source allowlist, and all four transaction-cost variables are configured.
- It explicitly lists non-configurable blockers that still require implementation or independent verification: vendor-specific licensed market-data integration and independently verified news/macro/cross-asset feeds, independent AI agents, physical repository isolation, real-market validation and external scientific review.
- This route is diagnostic only. It never enables trading, broker execution, strategy promotion, or deployment. `/health` is a liveness check, not an operational approval.

## External AI specialist evidence contract (integration boundary)

- `POST /api/research/specialists/input-manifest` builds a server-side manifest from a checksum-verified stored snapshot and verified context/scientific evidence references.
- `POST /api/research/specialists/evidence` validates an external specialist response against the exact manifest, operator-approved provider ID, model identity, role, as-of timestamp, evidence references, dissent, assumptions, latency/cost and calibration status; it stores the response in an append-only SHA-256 registry.
- `GET /api/research/specialists/evidence` lists stored responses by snapshot/family/role. Output can be SUPPORT, CONTRADICT, NEUTRAL or ABSTAIN. Uncalibrated outputs must not publish numeric confidence; ABSTAIN requires a reason.
- Specialist output is tagged `EXTERNAL_MODEL_OUTPUT_UNVERIFIED` and `ADVISORY_EVIDENCE_NOT_A_VOTE`. It cannot emit BUY/SELL/orders, hard-veto a family lane, approve a method, or enable promotion/trading. The ResearchDirector now loads stored, snapshot-and-family-matched specialist receipts into the chief as advisory evidence on the next research cycle; dissent raises an attention flag but never becomes an automatic veto.
- Required allowlist: `IMI_APPROVED_SPECIALIST_PROVIDERS`; it is empty by default. No external AI provider is currently connected. The contract is an integration boundary, not a claim that independent agents are running.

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
- Five organizational families: four horizon-specific baseline families (SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT) plus the isolated INDEPENDENT_AI candidate-only family. INDEPENDENT_AI is not a fifth trading horizon and has no signal/order authority.
- Default market-data provider is disabled. Missing data returns WAIT/NO_DATA; no prices are fabricated.
- Six baseline deterministic specialist review roles and an 11-role chief-decision evidence council are implemented as rule-based checks and diagnostics, not connected external AI models.
- `POST /api/research/run`: runs the four-family shadow cycle.
- `POST /api/research/snapshots`: validates and stores an immutable historical market snapshot in SQLite, with a SHA-256 checksum, provenance metadata, strict OHLC/timestamp checks, a 20 MiB payload cap and an idempotent snapshot ID.
- `GET /api/research/snapshots` and `GET /api/research/snapshots/{snapshot_id}`: list or retrieve stored snapshots; retrieval re-verifies the checksum.
- `POST /api/research/snapshots/{snapshot_id}/evaluate`: runs all four cost-aware walk-forward experiments against the stored, checksum-verified snapshot; persists results in SQLite.
- Frozen parameter-grid preregistration uses contract `imi-parameter-grid-v2`: each candidate has a unique hypothesis ID bound one-to-one to an immutable multiplicity-family preregistration; method, alpha, correction, data snapshot, costs and temporal purge assumptions are checked before the grid can be stored. Grid evaluation remains a research screen; candidate-specific evidence linkage and confirmatory assessment are still blocked.
- Candidate-level OOS evidence is generated one hypothesis at a time through `POST /api/research/parameter-grid-preregistrations/{grid_id}/candidate-evidence`, persisted in an append-only SHA-256 registry, and listed through the corresponding `GET .../candidate-evidence` route. Each record binds the grid/science/snapshot digests, candidate hypothesis, fold geometry, bar indices, timestamps, gross/net trade returns and all four costs.
- Stored candidate evidence can be screened through `POST /api/research/parameter-grid-preregistrations/{grid_id}/candidate-evidence/{hypothesis_id}/assess`. The scientific evaluator verifies trade timestamps against the exact source-snapshot bar indices and checks train-label end, purge gap and non-overlapping OOS folds. The result remains research-only; missing mathematical proof, approved licensed data, or complete multiplicity evidence keeps the relevant gates blocked.
- A complete family adjustment is available through `POST /api/research/parameter-grid-preregistrations/{grid_id}/assess-complete-family`; it accepts no p-values and requires a stored candidate evidence record plus stored scientific assessment for every preregistered hypothesis. After a successful family adjustment, the preregistered primary hypothesis can be re-assessed with body `{"multiplicity_assessment_id":"..."}` at its candidate-evidence assess endpoint to verify the family-adjusted primary result.
- Multiplicity API inputs now contain only hypothesis IDs, evidence digests and stored scientific-assessment IDs. Raw p-values are derived from the immutable server-side assessment ledger; caller-supplied p-values are rejected.
- `POST /api/research/evaluate`: compatibility endpoint for direct, supplied historical snapshots; persists results in SQLite.
- `GET /api/research/experiments`: lists saved experiments.
- `GET /api/audit/latest`: reports signal outcomes and experiment status.
- The 22:30 Berlin job evaluates each newly stored snapshot once across all four families, then runs the daily audit and autonomous review planner. Nightly snapshot evaluation is skipped closed unless all four explicit cost settings (`IMI_SPREAD_BPS`, `IMI_COMMISSION_BPS`, `IMI_SLIPPAGE_BPS`, `IMI_SWAP_BPS`) are configured; it never invents transaction costs. The nightly self-audit now runs the diagnostic → targeted invention → readiness-evaluator loop for each of the four families, persists up to 32 gap-routed hypothesis specifications in an append-only invention ledger, and keeps them blocked pending real evidence. It also creates isolated research proposals from observed TP/SL outcomes or missing evidence and deduplicates the daily report. It never changes or deploys a strategy.
- Family holding periods in the current research baseline are 1, 3, 12 and 3 input bars respectively. These are experimental defaults, not established optimal horizons. Supply the intended timeframe and do not compare results across different timeframes without normalization.
- The evaluator uses sequential expanding training windows, family-specific holding periods (1/3/12/3 bars), and non-overlapping out-of-sample trades. It reports gross/net returns, estimated costs, descriptive win rate, profit factor and drawdown. Out-of-sample inference now reports Newey-West/Bartlett HAC uncertainty, calendar-session cluster-robust uncertainty, estimated intracluster correlation, temporal/cluster design effects and conservative effective sample size. The statistical gate requires at least 30 effective OOS observations, at least 10 independent date clusters and a dependence-aware t-statistic threshold; this remains a screening rule, not a formal proof or fully multiple-testing-adjusted inference.
- Both walk-forward API endpoints now compare the four families on one common out-of-sample candle timeline. Each evaluator emits a transient timestamp/return pair for every OOS input bar; a bar with no trade is explicitly represented as zero return, while absent or misaligned timestamps fail closed. The paired circular moving-block bootstrap applies identical sampled time blocks to all families, preserving serial and contemporaneous cross-family dependence. It normalizes net log return by each family's held input bars, reports paired confidence intervals and top-rank probabilities, Holm-adjusts pairwise tests, and returns the deterministic seed, block length, aligned-bar count and eligible-family/test counts. At least two families with 8 or more OOS trades are required. Raw trade and aligned return samples are removed before experiment persistence. This remains a research comparison: it does not mark open positions to market, model overlapping position paths, capital occupancy, leverage, margin or portfolio interactions; zero-return bars do not mean capital was available or risk-free.
- A 2/3-state Gaussian hidden Markov model is available for regime research. Each walk-forward fold fits it only on that fold's training returns and reports filtered and one-step-ahead state probabilities, transition matrix, fitted state means/variances, log-likelihood, AIC and BIC. States are ordered by fitted volatility. This is diagnostic context only and never casts a signal vote or overrides an evidence gate. Parameters are fitted by deterministic EM maximum likelihood; the posterior is Bayesian filtering conditional on point estimates, not full Bayesian parameter uncertainty.
- The same training-only research report includes a bounded Gaussian GARCH(1,1) quasi-likelihood grid fit and a local-level Kalman state-space filter. It reports conditional volatility forecasts, persistence/half-life, filtered level and state uncertainty. Both are diagnostic only; the GARCH grid is deliberately coarse and neither model is an operational risk or signal override. Model fitting uses at most the latest 10,000 contiguous training returns per fold.
- Training-only signal-processing diagnostics include a Hann-windowed FFT spectrum, multi-level Haar discrete wavelet detail energy and an FFT-based Hilbert analytic signal with last-point amplitude/phase. The most recent 2,048 returns are used for spectral calculations. These are descriptive tools; finite-window effects and non-stationary cycles prevent treating peaks or phase as proven forecasts.
- A small CART regression tree and one-hidden-layer tanh MLP are compared on lag/rolling-return features. The evaluator creates chronological train/validation/test segments with horizon-sized purge gaps, fits feature scaling on training rows only, caps model fitting at the latest 2,000 training rows and reports test MAE/RMSE/directional accuracy against a zero-return baseline. These are research baselines, not production prediction engines; no model is auto-selected or promoted.
- Bayesian online change-point detection uses a Normal-Inverse-Gamma predictive model and a constant-hazard run-length posterior. A reset uses the prior predictive density; the report includes change probabilities, top candidate change points and run-length uncertainty. It is fit only on the current fold's training returns, with a bounded 300-state run-length window. This is a prior-dependent research detector, not a confirmed regime label.
- Synthetic/test/demo source labels are explicitly blocked from passing the data-sufficiency gate. Data sufficiency also fails closed unless the exact provider identifier is present in the operator-controlled `IMI_APPROVED_DATA_SOURCES` comma-separated allowlist and the snapshot supplies both `source_license_ref` and `provider_dataset_id`. These fields are retained in the immutable snapshot checksum and carried into evaluation. This is an operator attestation boundary, not automatic verification of a vendor contract: the operator must independently verify licence, permitted use, vendor identity and dataset lineage before allowlisting a source. The allowlist is empty by default, so a user-supplied label such as `licensed-feed` cannot make data eligible by itself. Synthetic data is used only in unit tests.

## Dependence-aware statistical power

- `POST /api/research/power/preregister` stores an immutable pre-registration of alpha, target power, return standard deviation, minimum detectable effect (MDE), and temporal/cluster dependence assumptions. The normal-approximation calculation returns independent and dependence-inflated raw sample requirements.
- `POST /api/research/power/{analysis_id}/assess` assesses an observed OOS count against those frozen assumptions. Optional observed return values and cluster IDs add empirical dependence diagnostics; observed design effects can only increase the pre-registered assumptions, not reduce them.
- `GET /api/research/power/preregistrations` lists the append-only pre-registration ledger. Assessments are separately appended and cannot overwrite the original assumptions.
- Effective sample size uses an initial-positive-sequence autocorrelation estimate and a conservative maximum of temporal and cluster design effects to avoid multiplying overlapping corrections. The cluster-robust variance uses a finite-sample CR1 correction.
- The walk-forward evaluator now runs a circular moving-block bootstrap on each declared parameter candidate's untouched OOS returns. It reports a percentile confidence interval and a one-sided null-centered bootstrap p-value; blocks preserve local serial ordering.
- Candidate p-values are corrected with Holm's family-wise error procedure within each parameter grid, then the selected-candidate p-value is conservatively Bonferroni-adjusted across all four research families. A statistical screen requires the adjusted p-value to be at most 0.05 and the conservative selected-candidate lower confidence bound to be positive, in addition to the existing HAC/cluster conditions.
- The bootstrap uses a deterministic seed and 999 resamples by default for reproducibility. This remains a finite-sample research screen; block length, resample count and hypothesis scope must be pre-registered for formal confirmatory claims. The original preregistered parametric power calculation uses a normal approximation; a separate empirical circular block-bootstrap prospective power planner is also available.
- A separate planning route is available at `POST /api/research/power/bootstrap-plan`. It accepts a separate pilot return series and estimates two-sided prospective power under an additive MDE using circular moving-block resampling, a centered null distribution and Monte Carlo uncertainty. It tests a documented increasing sample-size grid and reports the first tested size reaching target power, or that the target was not reached within the configured maximum. The raw pilot values are used transiently and are not written to the ledger; only their SHA-256 fingerprint, count and frozen assumptions are pre-registered. This requires at least 20 non-constant pilot observations. Pilot data must be independent of the final confirmatory OOS sample. The estimate assumes stationarity within resampled blocks and an additive location-shift alternative; it is a sensitivity/planning estimate, not proof of achieved future power. Report sensitivity to pilot window and block length.
- MDE, volatility, alpha, target power and dependence assumptions must be frozen before final OOS evaluation. The API does not claim that a sample is sufficient merely because the raw row count meets a threshold.
- A legacy append-only study preregistration ledger remains available through `POST /api/research/studies/preregister` and `GET /api/research/studies`; it freezes named hypothesis IDs, planned looks, family-wise alpha and a Holm/Bonferroni method. **Its assessment route is now deliberately disabled:** `POST /api/research/studies/{study_id}/assess` returns HTTP 403 because caller-supplied p-values are not acceptable evidence. The legacy walk-forward endpoints also reject confirmatory-study linkage with HTTP 422 until their adaptive parameter-generation grid is frozen and cryptographically bound to the preregistration. These legacy study records must not be presented as confirmatory results. The supported evidence-bound path is the registered scientific-assessment workflow: freeze the scientific preregistration and multiplicity family, create stored candidate assessments, assess the complete family, then link that stored family receipt to the final registered scientific assessment. Missing or mismatched evidence remains BLOCKED.


## Chief decision engineer and closed-loop autonomy

- `POST /api/research/decision/{snapshot_id}` runs the single chief decision engineer against a checksum-verified stored snapshot. It opens four independent family lanes; specialist outputs are evidence, not votes. The central arbiter is the only component that can return an approved shadow decision.
- Specialist roles include data stewardship, technical analysis, regime diagnostics, news, macro/rates, cross-asset/index context, microstructure/liquidity, session attribution, quantitative statistics, risk/execution, performance quality and adversarial review. The current specialists are deterministic software checks and model diagnostics, not a set of connected external AI agents.
- Each family must independently pass the five scientific gates, all critical specialist checks, at least 30 effective OOS observations, at least 10 independent date clusters, a positive net-expectancy lower confidence bound, and its pre-registered win-rate target. A high win rate alone is not sufficient. If the required target or evidence is missing, the family returns WAIT. Caller-supplied evidence flags are explicitly marked unverified by the API and cannot be treated as independent proof.
- News and macro feeds must be explicitly marked complete/verified; each supplied event must have a timezone-aware timestamp no later than the market snapshot. Future-dated or malformed items fail closed. An empty event list is only accepted when the caller attests that the corresponding feed was checked and complete.
- Session labels are approximate UTC buckets. They are not broker-specific market calendars and do not yet account for daylight-saving changes, holidays, or venue-specific liquidity. They are diagnostics, not a signal trigger.
- `POST /api/research/autonomy/cycle` connects the diagnostic engine, inventor and invention evaluator: diagnose missing capability/performance evidence; generate eight family-specific hypotheses routed to the identified gaps; evaluate each proposal's readiness; append the specifications to the invention ledger. The evaluator checks the five gates, effective sample size, independent date clusters, immutable dataset fingerprint, baseline, purged walk-forward, untouched holdout, all-in cost model, multiple-testing report and adversarial review. Missing evidence leaves the proposal blocked.
- A proposal marked `READY_FOR_SANDBOX_EXPERIMENT` is eligible only for a separately isolated research sandbox. It is never a production signal, and production promotion remains forbidden. Evidence passed to the readiness endpoint is caller-supplied and not independently attested.
- `POST /api/research/tools/select` evaluates candidate tools only within an exact family/session/regime segment. It requires sufficient effective OOS sample, independent date clusters, positive net-expectancy lower bound, all costs, untouched holdout and multiple-testing controls. It returns BASELINE_ONLY if none qualify. The current endpoint accepts caller-supplied performance records and labels them unverified; it is a research-routing primitive, not autonomous production tool switching.
- The system currently has no live news, macro, rates, cross-asset, order-book, broker execution, or external AI-agent connections configured. Those integrations require provider contracts, timestamp-safe adapters, independent verification and their own tests. The chief engineer cannot honestly claim to monitor the whole market until these feeds are connected and healthy.
- Four family engines remain separate. Performance, tools, win-rate targets, calibration and evidence must be segmented by family, session, regime and instrument; one family's result cannot be borrowed by another. No forced signal quota is used: signal frequency must emerge from validated evidence, not from a target count.

## Constrained autonomous invention\n\n- `POST /api/research/inventions/generate` creates up to 32 deterministic, versioned hypothesis specifications across SCALP, SWING, MULTI_DAY and FUTURE_TURNING_POINT, or for one selected family. The finite grammar composes interpretable price/volatility/structure/context relationships and family-specific parameter spaces.\n- Each proposal includes a falsifiable expected effect, required data controls, a chronological purged walk-forward protocol, untouched holdout, all four transaction-cost components, baseline/ablation checks, multiple-testing correction, as-of/no-lookahead audit, and the five acceptance gates.\n- `GET /api/research/inventions` lists the append-only SQLite invention ledger. IDs are deterministic SHA-256 fingerprints of the canonical specification; repeat generation is idempotent. `POST /api/research/inventions/{invention_id}/evaluate` records an evidence-packet assessment, and `GET /api/research/inventions/{invention_id}/evaluations` retrieves the append-only assessment history with an evidence SHA-256 fingerprint.\n- This is constrained hypothesis invention, not arbitrary source-code generation. The DSL is intentionally non-executable; no proposal can modify a signal engine, generate a live signal, connect to a broker, or deploy itself. Each proposal remains `SPECIFICATION_ONLY_NOT_EXECUTABLE` until a separate evaluator is implemented and independently validated.\n\n## Transaction costs and evidence
The stored-snapshot walk-forward API requires all four cost components in basis points: `spread_bps`, `commission_bps`, `slippage_bps`, and `swap_bps`. These are summed and charged per round-trip research trade. If the supplied cost model does not reflect the intended instrument, broker, direction and holding period, the economic result is not meaningful.

Five gates are fail-closed: mathematical validity, statistical screen, data sufficiency, temporal/OOS evidence and net economic validity. A positive experiment is still marked pending independent review; there is no automated promotion or live method replacement.

## Snapshot integrity and provenance
The walk-forward evaluator also rejects a snapshot whose declared source timestamp precedes its latest candle, preventing future-dated market rows from silently entering an earlier research snapshot. Snapshot IDs are immutable: resubmitting identical content is idempotent, while reusing an ID for different content returns a conflict. The checksum covers the normalized provenance and full candle payload. Snapshot storage does not prove that a provider is authentic or licensed; independent source verification, licensing and freshness checks remain a separate required step. A stored snapshot is evidence material, not proof of market-data quality.

## Security and operational boundaries
- Local development is open by default. Before network exposure set `IMI_ENV=production` and a strong `IMI_API_TOKEN`; API calls then require `Authorization: Bearer <token>`. To make a dataset eligible for the data-sufficiency gate, explicitly configure `IMI_APPROVED_DATA_SOURCES` with exact provider identifiers and submit `source_license_ref` plus `provider_dataset_id` with each snapshot/evaluation. Leave this setting empty until licence and lineage have been independently checked.
- No broker connection, order endpoint, or live execution exists.
- Generic HTTPS adapters for candles and NEWS/MACRO context are implemented, but no provider endpoint or credentials are configured by default. Configuration is not proof of feed completeness, vendor authenticity or licensing; source contracts, timestamp/data-quality checks and independent verification remain mandatory.
- `IMI_ENABLE_SCHEDULER=true` enables the 22:30 `Europe/Berlin` daily cycle. Set `IMI_SPREAD_BPS`, `IMI_COMMISSION_BPS`, `IMI_SLIPPAGE_BPS` and `IMI_SWAP_BPS` explicitly to enable nightly stored-snapshot evaluation; otherwise that stage records a skip reason. JSON reports are written under `data/audits/`.
- The current system can run bounded parameter-grid experiments and generate constrained non-executable hypotheses. It does not yet autonomously write and execute arbitrary new source code, train deep learning models, allocate cloud supercomputers, or replace a strategy. Those capabilities need a secured sandbox, compute budget, reproducible dataset registry, formal statistical controls, independent review and rollback.
- No win-rate, accuracy, or profitability claim is made. Synthetic data is used only in unit tests and is never a market feed.

## Isolation
All work is on `independent-market-intelligence/bootstrap` in a dedicated subdirectory of the shared `forex-signal-app` repository. A physically separate GitHub repository remains a required isolation task and cannot be completed with the currently available GitHub connection (which exposes no repository-creation operation). Do not merge to `main` or deploy until a separate repository is created, CI passes there, provider/data licensing is reviewed and the research process receives an independent audit.


## Restricted invention sandbox (research-only)

- `POST /api/research/inventions/{invention_id}/sandbox` runs a bounded, versioned JSON DSL program against a checksum-verified stored snapshot.
- The allow-listed operators are currently `momentum_threshold` and `range_breakout`; there is no Python, shell, SQL, dynamic import, network, or arbitrary-code execution.
- Required request field: `snapshot_id`. The server compiles the program from the registered invention's binding. Optional request fields are `parameter_values` (only predeclared windows), `costs_bps` (`spread`, `commission`, `slippage`, `swap`), `train_fraction` (0.5–0.9), and `folds` (2–8, default 3). An optional caller-supplied `program` is accepted only when it exactly matches the server compilation; arbitrary program submission is rejected.
- Entry is the next candle open after a signal; exit is the close after the declared holding bars. Trades do not overlap. The initial chronological segment is excluded from OOS scoring. The remaining period is divided into 2–8 chronological folds (default 3); each trade's entry and exit must remain inside its own fold, purging boundary-crossing trades. All four cost components are deducted per trade.
- Raw trades are returned for immediate inspection but are not persisted by the sandbox. No signals are emitted, no engines are changed, and promotion remains forbidden.
- The compiler accepts only an explicit `sandbox_binding` embedded in a registered invention specification. The first supported binding is the deliberately simple `bounded_momentum_baseline`, whose single-window momentum expression maps exactly to the allow-listed `momentum_threshold` operator. It selects only values already declared in that invention's parameter space.
- Other generated expressions remain specification-only. The compiler does not parse, approximate, or silently reinterpret unsupported free-form expressions. Supplying a custom program through the API is accepted only if it exactly matches the compiler output.
- Costs and the training fraction are caller-supplied study assumptions and must be preregistered by the research process before confirmatory interpretation.
- Sandbox results include fold-level trade counts and net returns. They are diagnostics, not acceptance-gate evidence: no automatic multiple-testing correction, independent cluster inference, calibrated probability, portfolio simulation or economic promotion decision is inferred from this restricted baseline. They do not establish profitability or meet the five-gate promotion policy.


## Segmented tool-performance memory (research-only)

- `POST /api/research/tools/attribute-oos` accepts timestamped, explicitly net-of-cost OOS observations and regime labels, and reports performance grouped by the four family lanes, approximate UTC session, and regime. Raw observations are transient and are not persisted.
- The attribution report deliberately does **not** estimate a confidence bound or claim tool superiority. A dependence-aware registered evaluator and independent review must supply that evidence before a tool can be considered eligible.
- `POST /api/research/tools/evidence` appends a compact evidence summary to the SQLite tool-evidence ledger. It fingerprints the summary and rejects raw candles, prices, trades, or return arrays.
- `GET /api/research/tools/evidence` filters the append-only evidence history by family/session/regime.
- `GET /api/research/tools/select-from-ledger` applies strict eligibility requirements only within the requested exact segment. Missing OOS sample, date clusters, positive confidence bound, cost accounting, temporal holdout, multiplicity correction, independent review, or provenance verification means `BASELINE_ONLY`.
- Evidence is caller-attested, not automatically vendor-authenticated. All selection APIs are research routing only; operational promotion and live trading remain forbidden.
- Session labels are approximate UTC buckets, not venue-specific DST-aware calendars. They must not be interpreted as exact London/New York exchange or broker session schedules.


## Timestamp-safe economic-news adapter (research context only)

- `POST /api/research/news/validate` validates provider event identifiers, timezone-aware release timestamps, currency, impact and snapshot as-of chronology. It requires operator-attested completeness and provider/dataset/licence references.
- Future events are rejected from historical decision context to prevent lookahead. Duplicate event IDs and malformed records invalidate feed completeness.
- `POST /api/research/news/high-impact-window` reports HIGH-impact release windows using explicit configurable pre/post intervals. It does not create events or fetch a vendor calendar.
- News remains context only, never a specialist vote or standalone signal. No real provider is configured, and provenance is not vendor-signature verified.


### Evidence-derived scientific evaluator API

- `POST /api/research/scientific-assessments` evaluates an artifact and immutable preregistration against five fail-closed gates: mathematical, statistical, data/provenance, chronological OOS, and net economics.
- Approved source names are read from server-side `IMI_APPROVED_DATA_SOURCES`; callers cannot self-approve a source through the request body.
- Each result is appended to `data/scientific_assessments.sqlite3`; `GET /api/research/scientific-assessments` retrieves the audit history.
- The API reports artifact authenticity as unverified. A screen pass is not proof of profitability, does not independently verify vendor licenses or input provenance, and never enables signal emission, production promotion, or live execution.


### Versioned scientific method-artifact identity (2026-12-20)

The five-gate evaluator now requires method artifacts to declare
`artifact_contract_version=imi-method-artifact-v1`, a stable method ID, DSL
version, and canonical method-definition text. The supplied SHA-256 must match
the UTF-8 bytes of that exact definition; a caller-supplied digest by itself
is not sufficient for the mathematical-validity gate. Missing, unversioned,
oversized, or digest-mismatched method definitions fail that gate closed.

This verifies artifact identity/integrity within the submitted payload only. It
does not authenticate who authored the method, prove its mathematical claims,
verify provider data or licensing, or replace independent scientific review.


The temporal OOS gate additionally requires every fold's train/test boundary
timestamps to exist in the artifact's observed timestamp series and test folds
to be strictly ordered and non-overlapping. A claimed fold outside the submitted
sample timeline fails closed. This is a structural chronology check; it does not
independently prove that the underlying training procedure avoided all leakage.


### Immutable scientific preregistration contract (2026-12-20)

New append-only registry: `app/research/scientific_preregistration_registry.py`,
with content-addressed `imi-preregistration-v1` records. A plan must freeze the
method ID/hash, research family, falsifiable hypothesis, primary metric,
alpha, minimum observations and independent clusters, planned looks, complete
spread/commission/slippage/swap assumptions, provider/license/dataset/snapshot
policy, temporal split/purge/holdout policy, and multiple-testing plan.
Duplicate identical plans are rejected; reads verify the stored digest.

API:
- `POST /api/research/scientific-preregistrations`
- `GET /api/research/scientific-preregistrations`
- `POST /api/research/scientific-assessments/registered`

The registered-assessment endpoint requires the submitted artifact method ID
and digest to match the frozen preregistration. This is a local append-only
record and digest check, not an external timestamped preregistration service or
proof of provider authenticity. All results remain research-screen only;
promotion and signal emission are forbidden.


### Dependence-aware statistical screening (2026-12-20)

The five-gate evaluator's statistical screen now uses the project's HAC
(Newey-West/Bartlett) and date-cluster robust uncertainty diagnostics rather
than the prior IID standard error. It reports the conservative maximum of HAC
and cluster variance, estimated effective sample size, design effect,
independent date-cluster count, preregistered one-sided alpha and critical
value. The statistical gate fails closed if effective observations or
independent date clusters miss preregistered minima.

This remains a screen, not confirmatory inference: method-specific circular
block-bootstrap design, final holdout protocol, and multiplicity control across
the full tested method family still need to be registered and independently
validated. It must not be used to claim profitability or authorize trading.


### Content-addressed dataset snapshot verification (2026-12-20)

The evidence evaluator now requires a canonical `snapshot_payload` object whose
SHA-256 matches `snapshot_sha256`. The payload must align exactly with the
assessed timestamps, gross and net return series, transaction-cost vector,
and provider dataset ID. A digest that merely looks like 64 hex characters is
not accepted as data provenance.

This proves only internal content consistency. The caller could still fabricate
the payload, and the evaluator does not independently authenticate the provider,
license, raw OHLC feed, or calculation that produced returns. Those checks
remain external/independent validation requirements.


The evidence snapshot envelope must also declare the exact contract version
`imi-evidence-snapshot-v1`; unversioned content is rejected even when its
computed digest is correct.


### Configured real market-data provider path (2026-12-20)

A fail-closed HTTPS adapter is available at `app/data/provider_client.py`.
It requires server-side provider URL, bearer token, provider ID, license
reference, and dataset ID; validates returned provenance, requested symbol and
timeframe, and the existing strict OHLC/timestamp snapshot contract; it does
not generate fallback or synthetic candles.

API: `POST /api/data/provider/snapshot` with `symbol` and `timeframe`.
The provider ID must also appear in `IMI_APPROVED_DATA_SOURCES`; successful
responses are saved into the immutable snapshot registry. Missing config
returns 503, provider contract/network errors return 502, and unapproved source
returns 403.

No actual vendor URL, key, license or feed is configured in this repository.
The adapter is an integration boundary, not evidence that a real provider is
connected or data is currently flowing.


## News and macro context evidence contract (new; provider integration pending)

- `app/research/context_evidence.py` validates provider-supplied NEWS or MACRO evidence envelopes with an operator-approved provider ID, explicit licence reference, dataset ID, timezone-aware observation/release times, non-empty uniquely identified items and a canonical SHA-256 payload digest.
- News items require title, impact tier, supported currency codes, scheduled event time and explicit released status. Macro items require metric/currency, release time and finite actual/consensus/previous values (or null).
- Evidence older than the configurable default seven-day freshness window or implausibly future-dated is rejected. Hash mismatch, unapproved source and missing licence provenance fail closed.
- Validation returns a content-addressed evidence receipt, not a directional forecast or trade signal. It does not connect to a vendor, verify the legal contract or prove provider authenticity; no feed credentials/provider endpoints are configured. News/macro influence remains research-context-only, promotion is forbidden.


### Context evidence ingestion and immutable receipt APIs
- `POST /api/research/context-evidence` accepts a provider envelope, validates it against `IMI_APPROVED_DATA_SOURCES` and the news/macro contract, then appends a receipt to `data/context_evidence.sqlite3`. Identical evidence is idempotent; same identity with changed receipt conflicts.
- `GET /api/research/context-evidence?limit=100&kind=NEWS` lists receipts; `kind` can be NEWS or MACRO.
- `GET /api/research/context-evidence/{evidence_sha256}` retrieves a receipt and recomputes its evidence identity before returning it; tampering returns an integrity error.
- API requires the existing authorization guard outside local development. Unapproved provider IDs and invalid payloads return 422; immutable receipt conflicts return 409; no data is used as a signal, forecast or promotion input.
- API and registry tests added. CI run 50583356649 completed Python tests and compileall successfully on commit 037c31599b8dfed9bff03295b5ba3cadb1235ad6; source-package job was queued at the time checked. Later API/registry commits require a new CI confirmation.


### Configurable real news/macro provider adapter (integration boundary)
- `POST /api/data/provider/context?kind=NEWS` or `kind=MACRO` calls the configured provider adapter, validates the returned envelope against the operator-approved source list, and stores the immutable receipt.
- Required server environment: `IMI_CONTEXT_PROVIDER_URL` (HTTPS only), `IMI_CONTEXT_PROVIDER_TOKEN`, `IMI_CONTEXT_PROVIDER_ID`, `IMI_CONTEXT_PROVIDER_LICENSE_REF`, `IMI_CONTEXT_PROVIDER_DATASET_ID`, and exact-host allowlist `IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS`. Never place provider secrets in client-side code or repository files.
- Provider contract: GET `{base_url}/v1/context/snapshot?kind=NEWS|MACRO`, Bearer token, JSON evidence envelope matching `app/research/context_evidence.py`. Response provider/license/dataset IDs must match configured values; redirects are disabled, errors fail closed, and no fabricated fallback is used.
- Missing configuration returns 503; HTTP/contract mismatch returns 502; source not allowlisted or malformed evidence returns 422; immutable receipt conflict returns 409. This is a generic adapter contract, not an already-connected commercial feed. No vendor URL, credentials or real data are configured. News/macro remains context only and cannot generate/promote trades.


## Market Anatomy & Wave Formation Intelligence

- `POST /api/research/snapshots/{snapshot_id}/wave-anatomy` runs a causal, OHLC-based diagnostic on an immutable stored snapshot; the dashboard exposes the same workflow after snapshot storage.
- The diagnostic reports recent and preceding directional movement, directional efficiency/consistency, volatility expansion, candidate origin candle, retracement, swing-break evidence and optional volume context.
- It distinguishes observed measurements from heuristic phase labels: directional impulse candidate, correction watch, deep counter-wave watch, reversal-breakout watch, exhaustion watch or unresolved structure.
- It never reads future candles, emits no calibrated probability or price target, and cannot create a signal. A phase label is not proof that a wave exists or that a reversal will occur.
- Tick-level order flow, order-book imbalance, Hawkes event intensity and execution/liquidity models require real event/book data. They remain unavailable until an independently licensed provider and schema are configured; OHLC candle proxies must not be presented as order-flow evidence.


## Current safety and scheduler audit (2026-12-20)

- The nightly scheduler is opt-in only: `IMI_ENABLE_SCHEDULER=false` by default. When explicitly enabled, it reads `IMI_AUDIT_HOUR`, `IMI_AUDIT_MINUTE`, and `IMI_TIMEZONE` at application startup. Invalid hour/minute values and unknown IANA timezones fail startup rather than silently selecting a different schedule.
- The example configuration uses `Europe/Berlin` at 22:30. This is a research audit schedule, not a production trading schedule.
- The scientific evaluator verifies method-definition identity with SHA-256, but this is not mathematical proof. Caller-supplied `mathematical_checks` are declarations only. Until a trusted server-side mathematical verifier is implemented and registered, the `mathematical_validity` gate remains BLOCKED for every submitted method.
- The dependence-aware HAC/date-cluster and circular block-bootstrap calculations are research screening diagnostics. Cross-method confirmatory inference still requires a complete immutable multiplicity-family preregistration and a linked family assessment; no profitability or production-readiness claim follows from a screening result.
- Latest verified code/test HEAD at this audit: `df42439f2d0582163c23ab8cd937b6b507b5925d`; CI run `50597639951`: **278 passed, 1 warning**, with both test and source-package jobs successful. Later documentation-only updates do not alter this tested code.


## Secure-by-default API environment (2026-12-20)

- Runtime default is `IMI_ENV=production`. If no API token is configured, protected API routes return HTTP 401.
- The unauthenticated local-development bypass exists only when the operator explicitly sets `IMI_ENV=development` and leaves `IMI_API_TOKEN` empty. Never expose development mode to a public network.
- The committed `.env.example` now defaults to production. Test-only development mode is isolated in `tests/conftest.py`; production-auth behavior is covered by dedicated security tests.
- Readiness remains `NOT_READY_FOR_LIVE_OPERATION` until all external data, licence, independent-review and repository-isolation blockers are resolved.


## Verified temporal purge and secure-default validation (2026-12-20)

- Scientific preregistration now accepts a purge gap only as a positive integer number of bars, candles or observations (for example `3 bars`); zero, free-form or non-numeric gaps are rejected before the plan is stored.
- The temporal evaluator independently counts the actual observations between each fold's `train_end` and `test_start` timestamps and compares that count with the frozen purge gap. A caller-supplied `purged=true` flag alone cannot satisfy this check.
- This is a structural timestamp check, not proof that upstream feature engineering, labels or model fitting are free of every possible leakage source.
- Runtime now defaults to `IMI_ENV=production`; without an API token protected routes return 401. Development bypass requires explicitly setting `IMI_ENV=development` and is for trusted local use only. The test harness sets this explicitly and production behavior is tested separately.
- Latest tested code/test commit: `156bd79d1110124777956b2a22356501dc8a30a4`; CI run `50598275846`: **285 passed, 1 warning**, with both test and source-package jobs successful.


## Restricted server-side mathematical verification (2026-12-20)

- Added versioned verifier `imi-restricted-math-verifier@1.0.0` with an explicit allowlist. Its first supported theorem is the log-return telescoping identity, bound to the exact canonical method definition and SHA-256 identity.
- Proof input contract `imi-math-proof-v1` requires the theorem ID, matching method digest, finite strictly positive price observations, and one finite log return per price transition. The verifier computes returns and the endpoint telescoping identity independently with a fixed server-side absolute tolerance of `1e-10`; caller-supplied tolerance and pass booleans are not accepted.
- The verifier uses log differences rather than price ratios to avoid overflow/underflow in intermediate ratios. Proof objects must match the exact schema.
- The evaluator's mathematical gate can pass only for this exact supported theorem with a valid proof and valid artifact identity. Unsupported or free-text methods remain BLOCKED. This is a narrow deterministic identity checker, **not** a general-purpose symbolic theorem prover and not a validation of arbitrary quantitative models.
- Registered assessments bind the method ID/digest to the frozen preregistration. Every mathematical verification attempt, including failed attempts, is recorded in a separate append-only SQLite ledger with a content digest and integrity-checked retrieval.
- Authenticated read endpoints expose the verifier manifest and immutable receipts. Promotion remains FORBIDDEN and signal emission remains DISABLED even if this mathematical gate passes; the other scientific gates and independent review remain mandatory.
- New tests cover deterministic success, wrong method/proof binding, tampered returns, invalid/non-finite price domains, unsupported methods, append-only mutation rejection, tamper detection and API audit receipts.
- Latest tested commit and CI result are pending; do not treat this implementation as validated until both workflow jobs pass.


## Frozen multiplicity family is now a statistical-gate dependency (2026-12-20)

- Scientific preregistration now freezes a reference to a separately registered multiplicity family: family ID, SHA-256, correction method, alpha and primary hypothesis ID. The family must exist first; its correction method and alpha must match the scientific preregistration.
- The registered scientific assessment endpoint supports a preliminary mode when `multiplicity_assessment_id` is omitted. It records a registered candidate assessment and computes its raw one-sided p-value, but the statistical gate remains BLOCKED until a complete-family assessment is linked.
- Multiplicity-family assessment now requires every candidate to reference a stored, content-addressed scientific assessment created through the registered assessment path. The candidate's artifact digest and raw p-value must match that stored assessment; the assessment must have passed mathematical, data, temporal and net-economic gates. Caller-entered p-values alone are rejected.
- Candidate assessments are bound to their registered primary hypothesis and the exact frozen family ID/digest. The family correction is performed only after every preregistered hypothesis is present.
- The final registered scientific assessment requires the stored family assessment ID. It verifies family identity/completeness, primary evidence digest, server-computed raw p-value, adjusted p-value and frozen family alpha. Missing, mismatched or non-significant family evidence keeps the statistical gate BLOCKED.
- Direct, unregistered assessment requests explicitly discard caller-supplied multiplicity receipts; they cannot manufacture a statistical PASS.
- Scientific assessment ledger now has append-only update/delete triggers, content-addressed records and integrity-checked reads; it supports safe migration of existing rows.
- Statistical inference uses a stable one-sided normal survival calculation via `erfc` to avoid cancellation in `1-CDF(z)`.
- This is still a research screening dependency. Provider authenticity, data independence, external scientific review and all other gates remain separate requirements; no promotion or signal emission is enabled.
- Latest verified code/test commit: `65b0e35bb155a4f2ee6e16d66dbe7dd40a90aa15`; CI run `50600032861`: **300 passed, 1 warning**, with compileall, dashboard JS validation, test and source-package jobs successful.


## Feature/label temporal leakage audit (2026-12-20)

- Supervised lag/rolling features are built only from returns strictly before each sample origin. The target is the sum of the next horizon returns beginning at that origin.
- Chronological train/validation/test splits now calculate target-end origins explicitly and fail closed if training labels reach the validation origin or validation labels reach the untouched test origin. Both gaps are reported as observed purged sample-origin counts.
- Boolean aliases are rejected for horizon, lookback, epoch count and return observations.
- Walk-forward evaluation now emits per-fold temporal boundary receipts. For each fold it records the latest possible training signal origin and label-end index, first OOS signal and entry indices, and the observed purge gap. It rejects a fold if the latest training label overlaps the first OOS signal or the gap is shorter than the holding horizon.
- Tests verify future observations beyond a sample target do not change its feature/label, changing a target-period return does not change pre-origin features, split boundaries remain disjoint, and walk-forward label/OOS boundaries are non-overlapping.
- Latest tested commit: 7be6abf9d9fab5ef3ef148f66c2a9271144e764f; CI run 50600320094: **305 passed, 1 warning**, both test and source-package jobs successful.
- Scope limitation: these checks verify the current supervised and walk-forward indexing logic. They do not prove every future feature generator, external label, provider revision, manual research choice or adaptive model-selection process is leakage-free. The caller-supplied parameter grid is not yet cryptographically bound to the scientific preregistration in this legacy walk-forward API.


## API authorization and signal-emission safety audit (2026-12-20)

- Static route audit found only `GET /health` and `GET /` (dashboard) unauthenticated. All other API routes call the bearer-token authorization guard. A source-level AST regression test now enforces this allowlist.
- The legacy `POST /api/signals` creation endpoint and `PATCH /api/signals/{signal_id}/status` lifecycle mutation endpoint now return HTTP 403 after authentication. They do not call the signal store. Historical signal listing remains read-only.
- Tests assert both routes remain disabled and verify the signal store is never invoked. The previous test that expected a WAIT signal to be stored was replaced by the disabled-emission assertion.
- Latest tested commit: `6c2a7fcb1cca0432f134ac23c3a808a85a1b1cac`; CI run `50600604633`: **307 passed, 1 warning**, both test and source-package jobs successful.
- No broker, order routing, execution or deployment endpoint is configured. This is still a research-only service.


## Request-body and API mutation hardening (2026-12-20)

- Added a pure ASGI request-size middleware with a 64 MiB maximum body. It rejects oversized declared Content-Length before application parsing and also counts streamed chunks when Content-Length is absent or misleading.
- Invalid or negative Content-Length returns HTTP 400; oversized bodies return HTTP 413. Tests cover declared-size rejection, streamed-size rejection and malformed headers.
- The API authorization AST test covers all route declarations and allows only the health endpoint and dashboard root to remain unauthenticated.
- Signal creation and signal lifecycle mutation routes return 403; historical signal listing remains read-only.
- Latest tested commit: `836157325b4bbe75bc6908c17afe308b41b1e04c`; CI run `50600801951`: **310 passed, 1 warning**, both test and source-package jobs successful.
- No application-level rate limiter is installed; rate limiting and TLS/host policy must be enforced at the deployment edge before any staging deployment. No staging deployment is currently authorized.

## Provider exact-host egress allowlist (2026-12-20)

- Market-data provider configuration additionally requires `IMI_ALLOWED_PROVIDER_HOSTS`, a comma-separated exact hostname allowlist. NEWS/MACRO provider configuration additionally requires `IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS`.
- Provider URLs must be HTTPS origins on port 443, with no embedded credentials, query, fragment or path prefix. The hostname must exactly match the operator allowlist. Local/internal hostnames and non-public IP literals are rejected.
- This is an application-layer destination guard, not a complete network firewall: DNS resolution can still change after validation. The market-data provider requires `IMI_MARKET_DATA_URL`, `IMI_MARKET_DATA_TOKEN`, `IMI_PROVIDER_ID`, `IMI_PROVIDER_LICENSE_REF`, `IMI_PROVIDER_DATASET_ID` and `IMI_ALLOWED_PROVIDER_HOSTS`; the NEWS/MACRO provider requires the matching `IMI_CONTEXT_PROVIDER_*` values plus `IMI_ALLOWED_CONTEXT_PROVIDER_HOSTS`. Before configuring a real provider, enforce outbound DNS/IP egress rules at the deployment/network layer and pin/monitor the vendor's published endpoints. Do not treat hostname allowlisting as vendor authentication or licence verification.
- No allowlist or provider credential is currently configured; provider fetching remains disabled/fail-closed.

## Market-data provider transport hardening (2026-12-20)

- Provider URL configuration now parses and validates the HTTPS authority instead of relying on a string-prefix check. It requires a hostname and rejects malformed ports, embedded username/password credentials, query strings and fragments.
- The owned production HTTP client disables automatic redirects. Provider credentials therefore are not automatically forwarded to a redirect target; a redirect response is treated as an HTTP error and fails closed.
- The adapter continues to require exact configured provider, dataset and licence-reference identity, requested symbol/timeframe matching, and the existing normalized OHLC/timestamp snapshot contract. Request or response failures do not fall back to synthetic candles.
- Added regression cases for credential-bearing URLs, query strings, fragments, missing hosts and malformed ports.
- This is transport/configuration hardening only. It does not configure a real vendor, verify the commercial licence, establish provider authenticity, or enable market-data ingestion by default. The provider remains disabled until all operator configuration and independent vendor checks are completed.
- Code commit: `dfa8e315bc3e24424643c39666b21a9577c059a6`; regression-test commit: `d543aeba08b46ae4fc76206cd0ad7226cd104fab`.
- Push CI run `50601020063`: **315 passed, 1 warning**; test and source-package jobs succeeded. The corresponding pull-request workflow is being checked separately; the documentation follow-up must also pass CI before this note is considered fully validated.

## News/macro provider URL hardening and CI follow-up (2026-12-20)

- The configurable NEWS/MACRO context-provider adapter now validates parsed HTTPS authority, requires a hostname, rejects malformed ports, embedded credentials, query strings and fragments, and disables automatic redirects on its owned HTTP client.
- The market-data and context-provider adapters both fail closed on transport/contract errors; neither falls back to synthetic or fabricated observations. Operator-supplied provider IDs, dataset IDs and licence references remain attestations, not independent vendor authentication or proof of contractual rights.
- Added malformed-URL regression coverage for credentials, query, fragment, missing host and invalid port. The first test commit exposed a test-only NameError because provider_config was not imported; the import was corrected in commit 5ff8f1f8657d4f0316b74466bd46ab26ee0729e0.
- Latest code/test CI on that commit: run 50601144568, 316 passed, 1 warning, with test and source-package jobs successful. Matching PR workflow 50601148834 also completed successfully with both jobs green.
- Documentation commit e2325c849507267a018fceaab62ed38c5031c489 was validated on the corrected branch head by those push and PR workflows.
- No real market/news/macro provider is configured or connected. Host/IP egress allowlisting, DNS pinning, TLS/host policy and edge rate limiting remain infrastructure responsibilities. No merge, deployment, signal emission, broker or trading execution is authorized.

## Immutable context-evidence ledger integrity hardening (2026-12-20)

- Context evidence receipts are now protected by SQLite update/delete triggers. Exact digest replay is idempotent; reusing an existing digest with different receipt content raises a conflict.
- Before a new receipt is stored, the registry recomputes the canonical evidence identity and rejects a caller-supplied digest that does not match the provider metadata and payload fingerprint.
- Both single-receipt retrieval and list retrieval verify the canonical digest. Listing no longer returns raw unverified JSON rows.
- The authenticated context-evidence list API converts ledger-integrity failures to a generic HTTP 500 response without exposing internal checksum details.
- Regression tests cover forged digest rejection, duplicate-content conflicts, append-only mutation rejection, tamper detection on get/list, and API error redaction. Test fixtures explicitly drop the immutability trigger only when simulating out-of-band database tampering.
- The first CI attempts exposed test/contract mismatches: conflict semantics were masked by early digest validation, and a tamper test attempted a normal UPDATE against the new immutable trigger. Both were corrected in commits 02ac7780e7c2fce779b127529cac045f5ff7a0f7 and 7928e39ba4f494709e7337ecf8f5b97c6566f2ec.
- Latest push CI on code/test head 7928e39ba4f494709e7337ecf8f5b97c6566f2ec: run 50601580312, **319 passed, 1 warning**; test and source-package jobs succeeded. A fresh PR workflow for the final Persian audit/continuation documentation head is pending; do not infer PR validation from push CI alone.
- This is local SQLite integrity hardening, not external timestamping, signed vendor attestation, or protection against a privileged operator who can replace the database and application files. No provider is enabled by default.


## Legacy confirmatory-study API fail-closed hardening (2026-12-20)

- Audit found that the legacy study assessment endpoint accepted caller-supplied p-values and could persist adjusted results without binding those values to stored evidence.
- The legacy POST assessment endpoint now returns HTTP 403; it does not call the study assessment registry. Legacy walk-forward requests that include confirmatory-study IDs return HTTP 422 because the adaptive parameter-generation grid is not frozen and bound to the study preregistration.
- Study preregistration remains available for recordkeeping but its response explicitly reports assessment disabled and the evidence-binding reason. No legacy result can be represented as confirmatory.
- The evidence-bound scientific assessment and frozen multiplicity-family APIs remain the intended route; candidates must match stored scientific assessments, artifact digests and server-computed raw p-values.
- Tests cover direct caller-p-value rejection, zero persisted assessments, and blocking of legacy adaptive-grid confirmatory linkage.
- Code commits: 7045af4289e7c46491dd6b00cdbf66ee53664e18 and a1d7b8aaf596422de31732ddd77a825267bb3feb; test commits: b0aadc88c59394ca1865e60797d99213fce18a4c, 629093b9c7578afb8a4d4463e98af09e970bd932, and 2686d2188836aae0505c11aaeae09f4edd0eabb7.
- CI run 50602242694 on the corrected code/test head: **320 passed, 1 warning**; test and source-package jobs succeeded.
- This is a fail-closed safety measure, not completion of the new frozen-parameter-grid confirmatory workflow. The legacy endpoint remains unavailable until that evidence contract is implemented and independently reviewed.

## Legacy study ledger immutability (2026-12-20)

- Added SQLite BEFORE UPDATE and BEFORE DELETE triggers to both legacy study preregistration and assessment tables. Existing rows remain readable; new preregistration/assessment inserts remain supported internally.
- The legacy caller-supplied assessment API remains disabled (HTTP 403), and adaptive walk-forward confirmatory linkage remains blocked (HTTP 422). These immutable legacy records are for audit/recordkeeping only and do not authorize a confirmatory claim.
- Added regression coverage for update/delete rejection on both tables.
- Latest test commit 64824263d0d98f6716ea8b9a6ad5b6758a942509: **321 passed, 1 warning**; push CI run 50602556703 completed both test and source-package jobs successfully.
- These SQLite triggers are application-level controls; they do not prevent privileged host/database replacement or substitute for external timestamping and independent review.


## Latest verified source package (2026-12-20)

- Source-package workflow commit: `9be8be612418254112d844cacde050769aa28d89`.
- CI run `50608258779`: **372 passed, 1 warning**; Python compileall, dashboard JavaScript validation, test and source-package jobs succeeded.
- The distributable ZIP now includes the non-secret `.env.example` template and explicitly excludes actual `.env`/environment-specific secret files, SQLite/database files and WAL/SHM sidecars, virtual environments and Python/test caches.
- The uploaded archive contained 139 safe source files (artifact `17358378303`).
- No runtime application code changed in this packaging correction. The remaining pytest warning is Starlette's deprecation notice for the legacy `httpx` TestClient integration.
- The application remains Shadow Research Only. No provider, external specialist, broker, signal emission, deployment or trading is enabled.


## Additive chief-engineer imaging and independent horizon lanes (2026-12-20)

- The chief decision response now includes IMI-CANDLE-IMAGING-001 plus the coordinated IMI-SPECIALIST-SCANNER-SUITE-001. The suite runs six independent diagnostic streams: OHLCV candle anatomy/momentum, wave anatomy, Fourier/Haar/Hilbert signal processing, Bayesian online change-point detection, GARCH(1,1) conditional volatility, and local-level Kalman state-space analysis.
- Each scanner has a stable ID, an explicit status, and independent failure handling. A short or invalid sample makes only the affected scanner unavailable; other scanners continue. These outputs are descriptive research evidence, not calibrated directional probabilities, votes, or trade signals.
- IMI-MULTI-TIMEFRAME-001 builds an as-of-safe context stack. It rejects context snapshots from another symbol, duplicate timeframes, and snapshots newer than the primary snapshot. Expected-but-missing context periods are reported rather than silently substituted.
- The four family primary data lanes are independently configured: SCALP=M5, SWING=H1, MULTI_DAY=D1, FUTURE_TURNING_POINT=M15. Context periods are SCALP=(M15,H1), SWING=(M15,H4,D1), MULTI_DAY=(H4,W1), FUTURE_TURNING_POINT=(M5,H1,H4). The mapping is explicit and configurable in ResearchDirector; an explicit legacy single-timeframe override remains available for controlled experiments.
- Each family uses only its own primary snapshot; no family silently borrows another family's timeframe or substitutes a different period. Missing primary data produces WAIT/NO_DATA. Missing context is reported as an incomplete multi-timeframe scan and surfaced to the chief's attention flags; it does not automatically veto unrelated families.
- The chief receives scanner coverage, multi-timeframe context, and disagreement/incompleteness attention flags in every family lane. These are advisory diagnostics; they do not bypass the five scientific gates, critical risk/execution checks, or event-specific validation.
- The scanner suite and timeframe stack are additive. Existing event intelligence, wave research, statistical models, specialist contracts, invention/evaluation registries, four family lanes, and nightly audit remain in place.
- These additions do not connect a vendor feed or external AI model. The provider remains disabled by default; real multi-timeframe coverage, DXY/index context, point-in-time news and macro feeds, and independent model providers require operator-approved licensed sources and credentials. No actual win rate or profitability claim follows from scanner count or CI success.
- CI must pass on the final branch head before this addition is considered validated. No merge, deployment, signal execution, or trading is authorized.


## Independent horizon hypotheses and risk/exit specialist

- SCALP, SWING and MULTI_DAY are separate horizon hypotheses. A short-horizon BUY can coexist with a multi-day SELL when the evidence describes a countertrend correction; neither direction is automatically vetoed by the other. The chief records disagreement as attention/context for review, not as a majority vote or universal blocker. Each horizon still requires its own data, cost-aware OOS evidence and acceptance gates.
- `RISK-EXIT-ENGINE-001` is a deterministic, research-only specialist. It estimates ATR from validated OHLC candles, places a provisional invalidation beyond the recent structural extreme with a volatility buffer, applies family-specific ATR search bounds, and checks whether observed opposing structure can support a minimum reward/risk geometry.
- The current family ATR bounds and reward/risk thresholds are explicitly unvalidated research parameters. They must be preregistered and compared in chronological walk-forward/OOS tests, including spread, commission, slippage, swap, gaps and event conditions, before any scientific approval.
- If the structural stop is outside the family volatility bound, the opposing structure cannot support the minimum reward/risk, or OHLC history is insufficient, the planner returns no valid geometry rather than forcing an artificially tight stop or distant target.
- The specialist is advisory and does not yet veto a research candidate. Position sizing and order execution remain disabled; pip value, quote-currency conversion, account risk budget and broker contract specifications must be independently verified before sizing can be computed.


## Four-family organization layer (shadow research only)

The additive organizational layer is described in `docs/IMI_ORGANIZATIONAL_ARCHITECTURE_001_FA.md`. It introduces four family managers (SCALP, SWING, MULTI_DAY, FUTURE_TURNING_POINT), family-scoped scanner dispatch, family-specific risk/exit adapters and separate append-only exit-plan ledgers. The manager packets preserve scanner gaps and specialist dissent; the Chief Decision Engineer reviews each family independently. The Super-Trader synthesizer maps horizon scenarios without majority voting or borrowing evidence across families. Dispatch profiles distinguish fast/high-priority SCALP screening from multi-stage SWING and deeper MULTI_DAY / turning-point research. The director now dispatches in priority order (SCALP, SWING, MULTI_DAY, FUTURE_TURNING_POINT), accepts explicit per-family deadline budgets, skips work whose budget is already exhausted, and quarantines analyses that finish late from chief acceptance. Budgets remain unbounded unless configured; synchronous scanners cannot currently be interrupted mid-call, so this is deadline-aware quarantine rather than hard real-time cancellation.

Authenticated read-only inspection endpoints (use `Authorization: Bearer <IMI_API_TOKEN>` outside development mode):

- `GET /api/research/organization/manifest`
- `GET /api/research/organization/families`
- `GET /api/research/organization/families/{family}/exit-policy`
- `GET /api/research/organization/families/{family}/exit-plans`
- `GET /api/research/organization/reports`
- `GET /api/research/organization/reports/{report_id}`

**Important limits:** family risk/exit adapters currently have separate identities, policies and evidence ledgers but still use the shared baseline geometry library. Their policy values are unvalidated research parameters, not proven independent strategies. The internal scanner suite is a deterministic research suite, not a set of connected external AI agents. No family emits a live signal, routes orders, or trades. Real-market/OOS policy validation, licensed external data, independent model providers, full self-evaluation feedback, invention promotion controls, UI, and physical repository isolation remain unfinished.


### Independent family specialist teams

Each family now has a distinct specialist-role roster exposed through:

- `GET /api/research/organization/families/{family}/team`

The roster maps family-specific evidence responsibilities (for example, SCALP microstructure/session roles versus FUTURE_TURNING_POINT reversal analysis) and reports whether an operator-approved provider ID exists. `APPROVED_PROVIDER_PRESENT_ROLE_CAPABILITY_UNVERIFIED` means an approved provider ID exists; it does not prove that the gateway is reachable or that the provider supports every listed role. External specialist execution remains separately gated by the configured HTTPS gateway and exact input/output contracts. Specialist outputs are advisory evidence only: no voting, no universal veto, no cross-family evidence borrowing, no calibrated numeric confidence without independent calibration, and no production promotion.


### ممیزی خودکار سازمانی (Self-Audit)

موتور `IMI-ORG-SELF-AUDIT-001@1.0.0` گزارش‌های واقعی ثبت‌شدهٔ مدیران خانواده را از نظر هویت مدیر، اختیار تصمیم، منشأ و هش کامل snapshot، یکپارچگی اسکنرها، deadline، وضعیت پنج دروازهٔ علمی، تعلق طرح SL/TP به خانواده و ثبت dissent بررسی می‌کند. رسیدهای ممیزی در SQLite به‌صورت append-only با SHA-256 ثبت و هنگام خواندن از نظر تمامیت بررسی می‌شوند.

- اجرا: `POST /api/research/organization/self-audits/run` (اختیاری: `family` و `limit`)
- مشاهده: `GET /api/research/organization/self-audits`
- این ممیزی امتیاز کیفیت یا احتمال موفقیت نمی‌سازد و دقت پیش‌بینی را ارزیابی نمی‌کند.
- عبور از کنترل‌های فرایندی، تأیید علمی یا عملکرد خارج از نمونه نیست.
- هر یافتهٔ مسدودکننده، آمادگی گزارش را رد می‌کند؛ تأیید خودکار، ارتقای پارامتر، سیگنال و معامله ممنوع‌اند.


## سیاست ظرفیت روزانه و کیفیت سیگنال

- هدف ظرفیت پژوهشی روزانه: SCALP برابر ۲۰ تا ۲۵، SWING برابر ۳ تا ۵ و MULTI_DAY برابر ۱ تا ۲ فرصت واجد شرایط است.
- FUTURE_TURNING_POINT سهمیه روزانه ندارد؛ فقط موقعیت خرید در کف/حمایت تأییدشده یا فروش در سقف/مقاومت تأییدشده و پس از تأیید برگشت بررسی می‌شود.
- کیفیت هدف، Win Rate کالیبره‌شده و مستقلِ خارج از نمونه **بالاتر از ۷۰٪** به‌همراه امید ریاضی خالص مثبت پس از تمام هزینه‌هاست.
- هر پنج دروازه علمی باید PASS باشند و شواهد اعتبارسنجی مستقل، کالیبراسیون و تطبیق هزینه‌ها موجود باشد تا candidate در شمار ظرفیت واجد شرایط قرار گیرد.
- کمبود تعداد هرگز با پایین‌آوردن معیار، تکرار candidate یا ساخت سیگنال جبران نمی‌شود؛ سازمان کمبود را گزارش می‌کند و به کشف ادامه می‌دهد.
- این سیاست فقط برنامه‌ریزی و حسابداری ظرفیت پژوهشی است؛ emission و اجرای تولیدی همچنان DISABLED هستند. داده/معیار ارسالی از caller به‌تنهایی مدرک علمی محسوب نمی‌شود.


## VPS deployment preparation

A hardened single-instance Docker deployment is now prepared in `Dockerfile`, `compose.yaml`, `requirements-runtime.txt` and `.dockerignore`. The detailed Persian operator runbook is `docs/IMI_VPS_DOCKER_DEPLOYMENT_001_FA.md`. The app binds to host loopback only, runs non-root, stores SQLite/audit files in a persistent named volume, uses a read-only container filesystem with a temporary `/tmp`, drops Linux capabilities and includes a healthcheck. No real secrets are included. CI validates Compose configuration and builds the runtime image; this is not a VPS deployment.


## تکمیل سازمان و اتصال هوش خارجی
- ممیزی سرتاسری سازمان، سه مسیر تشخیص، اختراع، ارزیاب، ممیزی شبانه و دفتر کیفیت هفتگی: `docs/IMI_ORGANIZATION_FULL_AUDIT_2026-12-21_FA.md`

- مدل عملیاتی و مسئولیت‌های سازمان چهارخانواده‌ای: `docs/IMI_ORGANIZATION_OPERATING_MODEL_002_FA.md`
- معماری، امنیت، قرارداد و دروازه‌های اتصال متخصصان AI خارجی: `docs/IMI_EXTERNAL_AI_INFRASTRUCTURE_001_FA.md`
- آمادگی استقرار Render و موانع آن: `docs/RENDER_DEPLOYMENT_READINESS_001_FA.md`
- راهنمای Docker/VPS: `docs/IMI_VPS_DOCKER_DEPLOYMENT_001_FA.md`

**وضعیت واقعی:** سازمان چهارخانواده‌ای، APIها، مدیران، دفترهای شواهد و پایهٔ client برای gateway پیاده‌سازی شده‌اند. Docker/VPS deployment template نیز آماده است. با این حال، کل سازمان هنوز تکمیل نهایی نشده است: جداسازی فیزیکی مخزن، role-specific multi-provider routing اکنون در client و readiness پشتیبانی می‌شود؛ اما تنظیم vendor routeها و capability verification، calibration receipt registry (فراتر از ممیزی توصیفی OOS موجود)، egress firewall/DNS enforcement، آزمون end-to-end و بازبینی مستقل باقی مانده‌اند. هیچ مدل خارجی متصل نیست؛ مقادیر `IMI_SPECIALIST_GATEWAY_*` و allowlist provider باید خالی بمانند تا مجوز جداگانه صادر شود.

این مستندات هیچ مجوزی برای merge، deploy، اتصال vendor یا مدل، استفاده از داده دارای مجوز، یا معامله ایجاد نمی‌کنند. وضعیت `SHADOW_RESEARCH_ONLY` و `trading=DISABLED` پابرجاست.


## Optional scheduled market polling (disabled by default)

- The opt-in scheduler can poll one separately licensed provider for the four core family timeframes: SCALP M5, SWING H1, MULTI_DAY D1 and FUTURE_TURNING_POINT M15.
- Set IMI_MARKET_SCAN_ENABLED=true, IMI_MARKET_SCAN_SYMBOLS=EURUSD,GBPUSD and IMI_MARKET_SCAN_INTERVAL_MINUTES=15 only after the market provider endpoint/token/provider ID/license/dataset/exact host allowlist are configured and the provider ID is included in IMI_APPROVED_DATA_SOURCES.
- Each returned snapshot is checksum-stored and re-read before scanning. Timeframe-specific freshness checks reject stale or future-dated data. The six diagnostic scanners and opportunity discovery are run independently per family/symbol snapshot; only the matching family candidate is registered.
- The scheduler job is not registered if configuration or provider approval is incomplete. A feed outage produces a per-symbol/family failure report; there is no synthetic or stale-as-live fallback.
- The job runs only while this single-process app host remains awake. It is not a 24/7 guarantee and does not connect news/macro or external AI automatically.
- Candidate registration still requires all four cost variables. Outputs remain research-only; signal emission, broker execution and trading are disabled.


## Four organizational evaluators and executive reporting

The organization defines four separate evaluator offices:
- Signal history: checks recorded TP/SL outcomes and descriptive performance from the signal/outcome ledgers.
- Independent invention evaluator: reviews proposed tools, models, methods and hypotheses independently of their inventor; preliminary readiness screening is not final scientific approval.
- Nightly organization evaluator: isolates audit stages, writes a nightly report, and stores it in the append-only executive ledger.
- Weekly quality improvement office: reviews the full organization over the prior seven days and records process-quality findings and corrective recommendations; its score is not predictive accuracy or profitability.

Nightly reports are exposed at `GET /api/research/organization/nightly-reports` and in the authenticated Chief inbox. Weekly reports remain available at `GET /api/research/organization/quality-office/weekly`. The detailed Persian charter is `docs/IMI_FOUR_EVALUATORS_CHARTER_001_FA.md`.

The nightly executive ledger is append-only and SHA-256 verified. New registry tests were added; the new code is pending a fresh CI run and is not yet certified by the previous CI result.

## VPS self-hosted runner validation

A manual-only workflow is available for validating the complete IMI Python test suite on the dedicated Linux VPS runner. It is intentionally not triggered by pull requests or pushes and does not receive provider/broker secrets or perform deployment/trading. See [IMI VPS runner validation record](docs/IMI_VPS_RUNNER_VALIDATION_001_FA.md) and run **IMI VPS self-hosted runner validation** from GitHub Actions only when the repository runner is online.

## External AI direct provider and VPS shadow runtime

- Specialist adapter supports the operator gateway (IMI_SPECIALIST_GATEWAY_PROTOCOL=gateway) and direct OpenAI-compatible Chat Completions (openai-compatible). Set URL to the provider's /v1 base (OpenAI: https://api.openai.com/v1), API key in IMI_SPECIALIST_GATEWAY_TOKEN, provider ID in the allowlist, and model ID/version in route settings. The model receives only derived-feature manifests, not raw candles. Identity/evidence references are built server-side; confidence is forced to uncalibrated/null and per-call cost is an operator estimate. Model output remains advisory and cannot issue orders or hard-veto a family.
- To deploy a persistent user-scoped VPS service, securely create $HOME/.config/imi/runtime.env and run bash independent_market_intelligence/deploy/install-vps-user-service.sh independent_market_intelligence as imi-runner. It creates a user systemd service on loopback port 8018, preserves SQLite data, excludes secrets from code sync, and checks health/readiness. Configure systemd user lingering on the VPS if it must remain active after logout; the script does not alter this host setting.
- Optional Actions automation is .github/workflows/imi-vps-shadow-runtime.yml. It deploys only when repository variable IMI_VPS_DEPLOY_ENABLED=true and secret IMI_VPS_RUNTIME_ENV are explicitly set. It asserts runner identity and deploys a shadow-only service. It does not touch Railway/ELIA QUANT or enable broker trading.
- External AI and live data require real credentials, approved source IDs, licensing review and a successful provider run. Signal delivery destinations require separate operator-configured credentials. Broker automation remains disabled until broker integration, account-specific risk limits, demo validation and explicit live-trading approval.

- Optional Telegram research alerts: set IMI_RESEARCH_ALERTS_ENABLED=true, IMI_TELEGRAM_BOT_TOKEN and IMI_TELEGRAM_CHAT_ID. Scheduled scans send only BUY/SELL diagnostic candidates with explicit "NOT A TRADING SIGNAL" language, source snapshot ID and score semantics. WAIT/no-direction candidates are skipped; delivery status is recorded in scan output. This is not a validated or execution-ready signal.


## Free public data feeds

This standalone change adds authenticated, no-key `/api/data/free/*` endpoints:
- GDELT DOC 2.0 news headlines, metadata and original URLs. Free/open with GDELT attribution; courtesy rate limits and coverage/latency limitations apply.
- Frankfurter reference FX rates and ECB daily reference rates. These are daily/central-bank reference data, not live bid/ask execution quotes.
- Eurostat macro/statistical REST API, free to access; dataset frequency and dimensions vary by series.
- Stooq daily historical FX OHLC CSV for a strict pair allowlist. It is not a streaming feed; access continuity and terms/redistribution rights need verification before use beyond research.

Every endpoint requires `Authorization: <IMI_API_TOKEN>`. Returned values include source IDs, URLs, retrieval time and explicit research-only classification. No synthetic data or false live quote is generated. Free does not guarantee real-time, unlimited requests, full coverage or independent validation. Research feeds do not directly authorize signals/orders; source freshness, licensing, quality, spreads, costs and out-of-sample gates must pass first.


Provider reference docs:
- GDELT DOC API: https://www.gdeltproject.org/
- Frankfurter API: https://frankfurter.dev/
- ECB Data API: https://data.ecb.europa.eu/help/api
- Eurostat API access and free data policy: https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction
- Stooq CSV endpoint/terms: https://stooq.com/q/d/l/ and https://stooq.com/db/h/


## VPS shadow deployment behavior

The IMI deployment workflow is scoped only to `independent-market-intelligence/bootstrap` and the dedicated self-hosted runner account `imi-runner`. It uses Python 3.11, installs the user-owned systemd service bound only to `127.0.0.1:8018`, and verifies health/readiness. If no private runtime env secret is supplied, the workflow creates a random 256-bit API token on the VPS and stores it in a mode-600 file; it never prints that token. Default first-run configuration enables only daily free public context collection; market scans, Telegram alerts, trading, and external AI credentials remain off. The free context bundle is written to `data/market_scans/latest_scan_with_context.json`. Access from outside the VPS requires a private SSH tunnel or a separately reviewed secure access layer; no public port is opened.
