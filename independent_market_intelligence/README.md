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
- The evaluator uses sequential expanding training windows, family-specific holding periods (1/3/12/3 bars), and non-overlapping out-of-sample trades. It reports gross/net returns, estimated costs, descriptive win rate, profit factor and drawdown. Out-of-sample inference now reports Newey-West/Bartlett HAC uncertainty, calendar-session cluster-robust uncertainty, estimated intracluster correlation, temporal/cluster design effects and conservative effective sample size. The statistical gate requires at least 30 effective OOS observations, at least 10 independent date clusters and a dependence-aware t-statistic threshold; this remains a screening rule, not a formal proof or fully multiple-testing-adjusted inference.
- Both walk-forward API endpoints now compare the four families on one common out-of-sample candle timeline. Each evaluator emits a transient timestamp/return pair for every OOS input bar; a bar with no trade is explicitly represented as zero return, while absent or misaligned timestamps fail closed. The paired circular moving-block bootstrap applies identical sampled time blocks to all families, preserving serial and contemporaneous cross-family dependence. It normalizes net log return by each family's held input bars, reports paired confidence intervals and top-rank probabilities, Holm-adjusts pairwise tests, and returns the deterministic seed, block length, aligned-bar count and eligible-family/test counts. At least two families with 8 or more OOS trades are required. Raw trade and aligned return samples are removed before experiment persistence. This remains a research comparison: it does not mark open positions to market, model overlapping position paths, capital occupancy, leverage, margin or portfolio interactions; zero-return bars do not mean capital was available or risk-free.
- A 2/3-state Gaussian hidden Markov model is available for regime research. Each walk-forward fold fits it only on that fold's training returns and reports filtered and one-step-ahead state probabilities, transition matrix, fitted state means/variances, log-likelihood, AIC and BIC. States are ordered by fitted volatility. This is diagnostic context only and never casts a signal vote or overrides an evidence gate. Parameters are fitted by deterministic EM maximum likelihood; the posterior is Bayesian filtering conditional on point estimates, not full Bayesian parameter uncertainty.
- The same training-only research report includes a bounded Gaussian GARCH(1,1) quasi-likelihood grid fit and a local-level Kalman state-space filter. It reports conditional volatility forecasts, persistence/half-life, filtered level and state uncertainty. Both are diagnostic only; the GARCH grid is deliberately coarse and neither model is an operational risk or signal override. Model fitting uses at most the latest 10,000 contiguous training returns per fold.
- Training-only signal-processing diagnostics include a Hann-windowed FFT spectrum, multi-level Haar discrete wavelet detail energy and an FFT-based Hilbert analytic signal with last-point amplitude/phase. The most recent 2,048 returns are used for spectral calculations. These are descriptive tools; finite-window effects and non-stationary cycles prevent treating peaks or phase as proven forecasts.
- A small CART regression tree and one-hidden-layer tanh MLP are compared on lag/rolling-return features. The evaluator creates chronological train/validation/test segments with horizon-sized purge gaps, fits feature scaling on training rows only, caps model fitting at the latest 2,000 training rows and reports test MAE/RMSE/directional accuracy against a zero-return baseline. These are research baselines, not production prediction engines; no model is auto-selected or promoted.
- Bayesian online change-point detection uses a Normal-Inverse-Gamma predictive model and a constant-hazard run-length posterior. A reset uses the prior predictive density; the report includes change probabilities, top candidate change points and run-length uncertainty. It is fit only on the current fold's training returns, with a bounded 300-state run-length window. This is a prior-dependent research detector, not a confirmed regime label.
- Synthetic/test/demo source labels are explicitly blocked from passing the data-sufficiency gate. Synthetic data is used only in unit tests.

## Dependence-aware statistical power

- `POST /api/research/power/preregister` stores an immutable pre-registration of alpha, target power, return standard deviation, minimum detectable effect (MDE), and temporal/cluster dependence assumptions. The normal-approximation calculation returns independent and dependence-inflated raw sample requirements.
- `POST /api/research/power/{analysis_id}/assess` assesses an observed OOS count against those frozen assumptions. Optional observed return values and cluster IDs add empirical dependence diagnostics; observed design effects can only increase the pre-registered assumptions, not reduce them.
- `GET /api/research/power/preregistrations` lists the append-only pre-registration ledger. Assessments are separately appended and cannot overwrite the original assumptions.
- Effective sample size uses an initial-positive-sequence autocorrelation estimate and a conservative maximum of temporal and cluster design effects to avoid multiplying overlapping corrections. The cluster-robust variance uses a finite-sample CR1 correction.
- The walk-forward evaluator now runs a circular moving-block bootstrap on each declared parameter candidate's untouched OOS returns. It reports a percentile confidence interval and a one-sided null-centered bootstrap p-value; blocks preserve local serial ordering.
- Candidate p-values are corrected with Holm's family-wise error procedure within each parameter grid, then the selected-candidate p-value is conservatively Bonferroni-adjusted across all four research families. A statistical screen requires the adjusted p-value to be at most 0.05 and the conservative selected-candidate lower confidence bound to be positive, in addition to the existing HAC/cluster conditions.
- The bootstrap uses a deterministic seed and 999 resamples by default for reproducibility. This remains a finite-sample research screen; block length, resample count and hypothesis scope must be pre-registered for formal confirmatory claims. The current statistical-power planning endpoint still uses a normal approximation; bootstrap-based power planning remains future work.
- MDE, volatility, alpha, target power and dependence assumptions must be frozen before final OOS evaluation. The API does not claim that a sample is sufficient merely because the raw row count meets a threshold.
- A separate append-only study ledger is now available: `POST /api/research/studies/preregister` freezes the study name, named hypothesis IDs, number of planned looks, family-wise alpha and Holm/Bonferroni method. `POST /api/research/studies/{study_id}/assess` requires exactly the preregistered number of p-values and a unique planned look number; alpha is spent conservatively as family-wise alpha divided by planned looks. `GET /api/research/studies` lists the ledger and assessment counts. For automatic confirmatory linkage, either walk-forward endpoint accepts `confirmatory_study_id` and `confirmatory_look_number`. The registered hypothesis IDs must exactly match the six ordered pairwise labels emitted by the four-family comparison (`FAMILY_A__VS__FAMILY_B`); the endpoint then records the comparison p-values itself, applies the preregistered correction and alpha spending, and prevents duplicate assessment of a look. A study with mismatched hypotheses or an unavailable family comparison fails closed. This still depends on honest pre-registration and does not correct unregistered studies or researcher degrees of freedom outside the declared look schedule.

## Transaction costs and evidence
The stored-snapshot walk-forward API requires all four cost components in basis points: `spread_bps`, `commission_bps`, `slippage_bps`, and `swap_bps`. These are summed and charged per round-trip research trade. If the supplied cost model does not reflect the intended instrument, broker, direction and holding period, the economic result is not meaningful.

Five gates are fail-closed: mathematical validity, statistical screen, data sufficiency, temporal/OOS evidence and net economic validity. A positive experiment is still marked pending independent review; there is no automated promotion or live method replacement.

## Snapshot integrity and provenance
The walk-forward evaluator also rejects a snapshot whose declared source timestamp precedes its latest candle, preventing future-dated market rows from silently entering an earlier research snapshot. Snapshot IDs are immutable: resubmitting identical content is idempotent, while reusing an ID for different content returns a conflict. The checksum covers the normalized provenance and full candle payload. Snapshot storage does not prove that a provider is authentic or licensed; independent source verification, licensing and freshness checks remain a separate required step. A stored snapshot is evidence material, not proof of market-data quality.

## Security and operational boundaries
- Local development is open by default. Before network exposure set `IMI_ENV=production` and a strong `IMI_API_TOKEN`; API calls then require `Authorization: Bearer <token>`.
- No broker connection, order endpoint, or live execution exists.
- No live data provider is configured. Provider integration requires independent source licensing, timestamp/data-quality checks and credentials.
- `IMI_ENABLE_SCHEDULER=true` enables the 22:30 `Europe/Berlin` daily cycle. Set `IMI_SPREAD_BPS`, `IMI_COMMISSION_BPS`, `IMI_SLIPPAGE_BPS` and `IMI_SWAP_BPS` explicitly to enable nightly stored-snapshot evaluation; otherwise that stage records a skip reason. JSON reports are written under `data/audits/`.
- The current system can run bounded parameter-grid experiments on user-supplied historical data. It does not yet autonomously write arbitrary new source code, train deep learning models, allocate cloud supercomputers, or replace a strategy. Those capabilities need a secured sandbox, compute budget, reproducible dataset registry, formal statistical controls, independent review and rollback.
- No win-rate, accuracy, or profitability claim is made. Synthetic data is used only in unit tests and is never a market feed.

## Isolation
All work is on `independent-market-intelligence/bootstrap` in a dedicated subdirectory. Do not merge to `main` or deploy until CI passes, provider/data licensing is reviewed and the research process receives an independent audit.
