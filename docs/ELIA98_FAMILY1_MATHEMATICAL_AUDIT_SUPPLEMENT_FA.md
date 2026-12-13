# ELIA98 — Family 1 Mathematical Audit Supplement
## Methods 001–007: Definition Consistency, Dependency, Path Geometry and Validation Gates

**Document type:** Research-only audit supplement  
**Status:** THEORETICAL / NOT EMPIRICALLY VALIDATED  
**Scope:** Family 1, recoverable historical methods METHOD-001 through METHOD-007 only  
**Architecture constraints:** Preserve the original 5×12 research structure, the historical METHOD-001…METHOD-070 identifiers, eight independent engine positions, and the three decision horizons SCALP / SWING / MULTI-DAY.

> This document supplements the existing audit. It does not create, rename, renumber, replace, or promote any historical method. METHOD-008…METHOD-012 remain UNRESOLVED until their original titles and source records are recovered. No method is assigned to an engine by this document.

---

## 1. Purpose and non-negotiable controls

The recovered material identifies several mathematical ambiguities that must be resolved before Family 1 features can be specified for implementation or compared for predictive value.

The supplement establishes:
1. a consistent distinction between mathematical definitions and derived features;
2. explicit dependency checks among return, velocity, acceleration and jerk;
3. a distinction between net displacement and total path length;
4. a distinction between signed and absolute deviation area;
5. safeguards for irregular timestamps, causal windows, quote side, spread and microstructure noise;
6. conditional-information and economic-utility gates before any feature is treated as independently useful.

**No empirical result is claimed.** Every proposed feature and test remains a hypothesis until executed on verified, point-in-time data with reproducible results.

## 2. Shared notation and data discipline

Let (P_t>0) be a clearly specified price series and (x_t=\ln(P_t)). Let timestamps be (\tau_t), with actual interval (\Delta\tau_t=\tau_t-\tau_{t-1}). Let (r_t=x_t-x_{t-1}).

Before calculation, each experiment must declare:
- instrument and pair (EURUSD or GBPUSD);
- price basis: Bid, Ask, Mid, or another explicitly justified series;
- source, timestamp convention, timezone and data-receipt timestamp;
- whether observations are ticks, quotes, or completed bars;
- actual elapsed time, not merely nominal timeframe labels;
- missing/duplicate/out-of-order observation policy;
- spread, slippage and commission treatment;
- decision timestamp and information cutoff.

For executable trading research, Mid-price may be useful for describing the underlying path, but entries/exits and cost-adjusted outcomes must use executable Bid/Ask-side assumptions. Bid and Ask must never be silently mixed within one feature definition.

For nonuniform timestamps, use time-aware finite differences or a justified local estimator. Do not divide every difference by a nominal constant when actual intervals differ. All smoothing and rolling transformations must be causal: at decision time (t), they may use only information available by (t).

## 3. Dependency audit: METHOD-001 to METHOD-004

### METHOD-001 — Logarithmic Return
Base definition:
\[
r_t=\ln(P_t/P_{t-1}).
\]
This is the reference transformation for the derivative-family dependency audit. It is not, by itself, evidence of predictive or economic value.

### METHOD-002 — Velocity
For equally spaced observations, a discrete velocity-like feature can be expressed as:
\[
v_t^{(x)}=\frac{x_t-x_{t-1}}{\Delta\tau}=\frac{r_t}{\Delta\tau}.
\]
Thus, with fixed spacing, velocity of log-price is a rescaling of METHOD-001. With irregular spacing, elapsed-time normalization changes the feature but does not automatically make it independent. The exact variable and units must be recorded.

### METHOD-003 — Acceleration
For equally spaced observations:
\[
a_t^{(x)}=\frac{x_t-2x_{t-1}+x_{t-2}}{(\Delta\tau)^2}
=\frac{r_t-r_{t-1}}{(\Delta\tau)^2}.
\]
Acceleration is a change in velocity; it is not a directional forecast. Positive acceleration does not necessarily mean price is rising, and negative acceleration does not necessarily mean price is falling. Its incremental value must be tested after conditioning on returns/velocity and relevant volatility controls.

### METHOD-004 — Jerk
For equally spaced observations:
\[
j_t^{(x)}=\frac{x_t-3x_{t-1}+3x_{t-2}-x_{t-3}}{(\Delta\tau)^3}.
\]
Equivalently, it is a second difference of log returns under this sampling convention. It is a change in acceleration, not an independent vote by definition. Higher-order differencing can amplify quote noise, spread bounce and timestamp irregularity. Smoothing, if tested, must be causal and its delay must be measured.

### Required dependency checks
- Compare each candidate with its exact algebraic parent features, not only with broad labels.
- Report pairwise and conditional dependence, feature ablations, and stability across regimes.
- Do not count METHOD-001…004 as four independent evidence sources merely because they have different names or units.
- Any feature retained as a separate input must demonstrate reproducible incremental information and decision utility, not just statistical correlation or an in-sample improvement.

## 4. METHOD-005 — Integral of Motion: resolve path meaning

Two distinct quantities must not be conflated.

### 4.1 Signed integral / net displacement
For a continuous path:
\[
I_{signed}=\int_{\tau_0}^{\tau_1}v(\tau)\,d\tau
=P(\tau_1)-P(\tau_0).
\]
For log-price velocity, the corresponding integral is the log-price change. This quantity is endpoint displacement and is therefore closely related to return/change over the same interval.

### 4.2 Absolute integral / total variation
\[
I_{abs}=\int_{\tau_0}^{\tau_1}|v(\tau)|\,d\tau.
\]
For discrete observations, a basic approximation is:
\[
I_{abs}\approx\sum_{i=1}^{n}|P_i-P_{i-1}|.
\]
This measures accumulated path movement, not net displacement. In the illustrative path that rises 10 units and then falls 7 units, net displacement is +3 while total variation is 17. This illustration is mathematical only, not market evidence.

For noisy sampled prices, realized total variation can be strongly affected by sampling frequency, quote noise and bid-ask bounce. Results must therefore be reported across justified sampling schemes and with robustness checks; do not assume higher-frequency observations are automatically better.

### 4.3 Derived path efficiency
\[
E_{path}=\frac{|P_{t_1}-P_{t_0}|}
{\sum_i|P_i-P_{i-1}|+\epsilon}.
\]
For a nonzero path this is bounded between 0 and 1, subject to consistent definitions and numerical handling. Values near 1 indicate a relatively direct sampled path; values near 0 indicate substantial back-and-forth movement. This is a derived feature of METHOD-005, not a new historical method or independent scientific source.

### 4.4 Required METHOD-005 tests
- INT-01 Signed Integral vs endpoint return/change equivalence.
- INT-02 Absolute Integral / discrete total variation correctness.
- INT-03 Path-efficiency bounds, denominator handling and incremental value.
- INT-04 Sampling-frequency and window-length sensitivity.
- INT-05 Quote-noise, spread-bounce and timestamp robustness.
- INT-06 Conditional Information Gain after return, velocity and volatility controls.
- INT-07 Stability across trend, range and high-volatility regimes.
- INT-08 Strict chronological out-of-sample replication.
- INT-09 Cost-adjusted decision utility using executable prices and realistic costs.

**Provisional judgment:** Signed integral is likely endpoint-change redundant over the same window. Absolute integral and path efficiency are candidate descriptors only; their incremental value is unproven.

## 5. METHOD-006 — Area Deviation from Mean

The definition must distinguish signed cancellation from absolute accumulated deviation.

### 5.1 Signed area
\[
A_s=\int_{\tau_0}^{\tau_1}(P(\tau)-\bar P)\,d\tau.
\]
Positive and negative deviations can cancel. The result depends on the declared mean and time weighting; it is not automatically a robust measure of dispersion.

### 5.2 Absolute area
\[
A_a=\int_{\tau_0}^{\tau_1}|P(\tau)-\bar P|\,d\tau.
\]
For equally spaced observations with a consistently defined sample mean:
\[
A_a\approx\Delta\tau\sum_{i=1}^{n}|P_i-\bar P|.
\]
Dividing by total observation time yields a time-average absolute deviation. With equally spaced observations, this is closely related to Mean Absolute Deviation (MAD). Therefore, the raw area is not automatically a new independent statistic; its time scaling and sampling convention must be explicit.

### 5.3 Mean and causality
Candidate reference levels (simple rolling mean, exponential moving average, or another causal estimator) must be compared as separate predeclared variants. A mean computed using observations later than the decision time is leakage. If a window is incomplete at decision time, only the available past observations may be used.

### 5.4 Normalization
A candidate scale-normalized form is:
\[
A_{norm}=\frac{A_a}{T\,s_t+\epsilon},
\]
where (T) is the elapsed window duration and (s_t) is a scale estimate calculated using only information available at the decision time. The exact choice of scale (e.g. rolling standard deviation of returns, price-level dispersion, or another justified scale) must be declared. The expression is an experimental normalization, not an established canonical definition. Check dimensional consistency and whether normalization adds information or merely rescales MAD.

For cross-pair comparisons, raw price-unit area is not directly comparable without a justified normalization. Test log-price and return-based variants separately; do not combine them under one undocumented label.

### 5.5 Required METHOD-006 tests
- AREA-01 Signed Area cancellation and dependence on the mean.
- AREA-02 Absolute Area implementation and time-weighting correctness.
- AREA-03 Direct comparison with MAD under matched sampling/window conventions.
- AREA-04 Comparison with standard deviation, variance and realized volatility without assuming equivalence.
- AREA-05 Window and mean-estimator sensitivity.
- AREA-06 Scale normalization, units and dimensional consistency.
- AREA-07 Conditional Information Gain after existing dispersion/return controls.
- AREA-08 Regime and cross-pair stability.
- AREA-09 Chronological out-of-sample replication.
- AREA-10 Net decision utility after trading costs.

**Provisional judgment:** Signed Area may cancel meaningful deviations. Absolute Area is closely related to time-aggregated absolute deviation/MAD. Independent value is unproven.

## 6. METHOD-007 — Curvature: geometric definition required

The second derivative of price with respect to time is not, by itself, the geometric curvature of a two-dimensional path.

If the intended path is the graph (y=P(\tau)) in price-time coordinates, its geometric curvature is:
\[
\kappa(\tau)=\frac{|P''(\tau)|}
{\left(1+(P'(\tau))^2\right)^{3/2}}.
\]
A signed curvature convention may retain the sign of (P''), but the convention and units must be stated. Because price and time units affect the graph's geometry, raw price-time curvature is sensitive to coordinate scaling and is not automatically comparable across instruments or timeframes.

If instead the intended path is a parametric curve (\gamma(u)=(x(u),y(u))), curvature is:
\[
\kappa(u)=\frac{|x'(u)y''(u)-y'(u)x''(u)|}
{(x'(u)^2+y'(u)^2)^{3/2}},
\]
where the parameterization, axes and scaling must be defined. A one-dimensional price series does not uniquely specify this alternative geometry without choosing a second coordinate (for example, time or another state variable).

### Required METHOD-007 decisions and tests
- CURV-01 Recover the original historical definition and intended coordinate system.
- CURV-02 Distinguish geometric curvature from the second time derivative (acceleration).
- CURV-03 Declare price/time scaling, sign convention and units.
- CURV-04 Test causal estimation and irregular-time robustness.
- CURV-05 Measure sensitivity to smoothing and quote noise.
- CURV-06 Compare directly with acceleration, return and other existing features.
- CURV-07 Test conditional information gain and ablation.
- CURV-08 Test regime and cross-pair stability.
- CURV-09 Replicate chronologically out of sample.
- CURV-10 Evaluate cost-adjusted decision utility.

**Provisional judgment:** Do not equate curvature with acceleration. No canonical METHOD-007 implementation should be selected until the historical definition and coordinate system are recovered.

## 7. Common validation protocol for Family 1

All candidate variants must pass the following gates before being considered for any engine input:

1. **Definition gate:** exact formula, units, sampling rule, window, source and missing-data behavior are documented.
2. **Causality gate:** no future bars, future-derived means, centered filters, revised data unavailable at decision time, or label leakage.
3. **Data-integrity gate:** timestamps, Bid/Ask, spread, completed bars, duplicates and data gaps are audited.
4. **Baseline gate:** compare with simple return, volatility and other appropriate baselines.
5. **Incremental-information gate:** evaluate a predeclared conditional information measure, such as (I(Y;X_{new}\mid X_{existing})), with suitable estimation, uncertainty intervals and leakage-safe validation. A positive point estimate alone is insufficient.
6. **Ablation/dependence gate:** remove the feature and compare the full model; quantify dependence among features and errors. Avoid double counting correlated evidence.
7. **Regime gate:** test trend, range, volatility and relevant market-state partitions without selecting regimes retrospectively to favor a result.
8. **Out-of-sample gate:** chronological train/validation/test separation, walk-forward replication, purging/embargo where labels overlap, and a final untouched test set.
9. **Robustness gate:** sensitivity to window, sampling frequency, smoothing, pair, timeframe and plausible data-quality variation.
10. **Economic gate:** evaluate executable Bid/Ask entries/exits, spread, slippage, commission, turnover, exposure, drawdown and uncertainty in net utility.
11. **Reproducibility gate:** version data, code, formula, parameters, experiment ID, cutoff timestamp, metrics and failure reasons.
12. **Acceptance gate:** a feature may be retained as an auxiliary input only if it improves reproducible out-of-sample decision utility without unacceptable instability. Statistical information gain without economic utility is not sufficient for trading acceptance.

## 8. Horizon-specific hypotheses (not findings)

| Horizon | Candidate use to test | Principal risks |
|---|---|---|
| SCALP | Short-window path efficiency, absolute path movement and curvature-like changes | Spread bounce, quote noise, latency, high turnover and cost dominance |
| SWING | Multi-bar path directness, deviation persistence and momentum-shape changes | Window selection, regime shifts and delayed confirmation |
| MULTI-DAY | Longer-window path efficiency and persistent deviation structure | Nonstationarity, overnight/weekend gaps, macro regime changes and sample-size limits |

The same feature must not be presumed to have the same definition, calibration or utility across horizons. Horizon-specific variants require separate, predeclared tests.

## 9. Relationship to the eight-engine architecture

This document defines research features and validation controls only. It does not create an engine, assign a historical method to an engine, or authorize an engine vote.

- Preserve eight independent engine positions and their existing contracts.
- Treat METHOD-001…004 as a potentially dependent derivative cluster until evidence establishes otherwise.
- Treat the absolute-path and area features as candidate descriptors, not independent votes.
- Require the meta-controller to account for feature dependence, shared inputs and correlated errors.
- Keep SCALP, SWING and MULTI-DAY as decision horizons, not additional engines.
- Keep all unvalidated research outputs non-executable; missing evidence must not be converted into BUY/SELL.

## 10. Consolidated provisional status

| Historical method | Current audit conclusion | Evidence status |
|---|---|---|
| METHOD-001 Logarithmic Return | Baseline transformation | Definition established here; predictive value not validated |
| METHOD-002 Velocity | Time-scaled return-like feature; dependency must be measured | Not independently validated |
| METHOD-003 Acceleration | Change in velocity; noise-sensitive | Not independently validated |
| METHOD-004 Jerk | Change in acceleration; high noise sensitivity and likely dependency | Not independently validated |
| METHOD-005 Integral of Motion | Signed form is endpoint displacement; absolute form is path variation | Formal ambiguity clarified; utility unvalidated |
| METHOD-006 Area Deviation from Mean | Signed cancellation vs absolute deviation; close relation to MAD | Formal ambiguity clarified; utility unvalidated |
| METHOD-007 Curvature | Requires geometric coordinate/parameterization definition | Original definition still requires recovery |

### Historical identity guard
- METHOD-001…METHOD-007 retain their historical identifiers and recoverable titles.
- METHOD-008…METHOD-012 remain **UNRESOLVED**; do not infer, invent or rename their titles.
- This supplement does not resolve the 5×12 = 60 structure versus the historical METHOD-001…METHOD-070 numbering.
- No changes are made to the status of methods 013–070, to the partial 12×12 dependency matrix, or to any unresolved historical attribution.
- No theoretical audit result is described as a completed backtest, empirical proof, validated signal, or production feature.

---

**Change-control note:** Research archive only. No application source code, live service, Railway configuration, database, ELIA QUANT service, market-data provider, or trading execution path is changed by this document.
