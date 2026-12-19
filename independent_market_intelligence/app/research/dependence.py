"""Dependence-aware inference for sequential financial observations.

This module deliberately uses conservative design effects: temporal HAC and
cluster dependence are estimated separately, then the larger variance
inflation is used (rather than multiplying overlapping corrections).
"""
from __future__ import annotations

from collections import defaultdict
from math import ceil, sqrt
from statistics import NormalDist, mean
from typing import Iterable, Sequence


def _finite(values: Sequence[float]) -> list[float]:
    out = [float(x) for x in values]
    if len(out) < 2:
        raise ValueError("at least two finite observations are required")
    if any(not __import__("math").isfinite(x) for x in out):
        raise ValueError("observations must be finite")
    return out


def _autocorrelations(values: Sequence[float], max_lag: int) -> list[float]:
    n = len(values)
    mu = mean(values)
    centered = [x - mu for x in values]
    gamma0 = sum(x*x for x in centered) / n
    if gamma0 <= 0:
        return [1.0] + [0.0] * max_lag
    result = [1.0]
    for lag in range(1, max_lag + 1):
        cov = sum(centered[i] * centered[i-lag] for i in range(lag, n)) / n
        result.append(cov / gamma0)
    return result


def _hac_long_run_variance(values: Sequence[float], max_lag: int) -> float:
    n = len(values)
    mu = mean(values)
    centered = [x - mu for x in values]
    gamma0 = sum(x*x for x in centered) / n
    result = gamma0
    # Bartlett/Newey-West kernel; max_lag is explicitly reported by caller.
    for lag in range(1, max_lag + 1):
        gamma = sum(centered[i] * centered[i-lag] for i in range(lag, n)) / n
        weight = 1.0 - lag / (max_lag + 1.0)
        result += 2.0 * weight * gamma
    return max(0.0, result)


def _cluster_variance_of_mean(values: Sequence[float], labels: Sequence[str]) -> tuple[float, int, float, float]:
    groups: dict[str, list[float]] = defaultdict(list)
    for value, label in zip(values, labels):
        groups[str(label)].append(value)
    g = len(groups)
    n = len(values)
    if g < 2:
        return float("inf"), g, 0.0, 1.0
    # CR1 cluster sandwich for an intercept-only mean model.
    residuals = [x - mean(values) for x in values]
    sums: dict[str, float] = defaultdict(float)
    for residual, label in zip(residuals, labels):
        sums[str(label)] += residual
    correction = (g / (g - 1)) * ((n - 1) / max(1, n - 1))
    variance = correction * sum(s*s for s in sums.values()) / (n*n)

    sizes = [len(v) for v in groups.values()]
    avg_size = n / g
    within_ss = sum((x - mean(v))**2 for v in groups.values() for x in v)
    between_ss = sum(len(v) * (mean(v) - mean(values))**2 for v in groups.values())
    df_within = max(1, n - g)
    ms_within = within_ss / df_within
    ms_between = between_ss / max(1, g - 1)
    denom = ms_between + max(0.0, avg_size - 1.0) * ms_within
    icc = 0.0 if denom <= 0 else max(0.0, min(1.0, (ms_between - ms_within) / denom))
    design_effect = max(1.0, 1.0 + (avg_size - 1.0) * icc)
    return max(0.0, variance), g, icc, design_effect


def dependence_diagnostics(
    values: Iterable[float],
    cluster_ids: Sequence[str] | None = None,
    max_lag: int | None = None,
) -> dict:
    """Return HAC/cluster robust uncertainty and conservative effective N."""
    x = _finite(list(values))
    n = len(x)
    lag = max_lag if max_lag is not None else min(n - 1, max(1, ceil(4 * (n / 100) ** (2 / 9))))
    if not isinstance(lag, int) or lag < 0 or lag >= n:
        raise ValueError("max_lag must be an integer in [0, n-1]")
    acf = _autocorrelations(x, lag)
    # Initial positive sequence: stop at first non-positive adjacent ACF pair.
    rho_sum = 0.0
    for k in range(1, lag + 1, 2):
        pair = acf[k] + (acf[k+1] if k+1 <= lag else 0.0)
        if pair <= 0:
            break
        rho_sum += pair
    temporal_deff = max(1.0, 1.0 + 2.0 * rho_sum)
    temporal_ess = min(float(n), max(1.0, n / temporal_deff))
    hac_lrv = _hac_long_run_variance(x, lag)
    hac_se = sqrt(hac_lrv / n) if hac_lrv > 0 else 0.0

    labels = list(cluster_ids) if cluster_ids is not None else [str(i) for i in range(n)]
    if len(labels) != n:
        raise ValueError("cluster_ids length must equal observations length")
    if any(label is None or str(label) == "" for label in labels):
        raise ValueError("cluster identifiers must be non-empty")
    cluster_var, cluster_count, icc, cluster_deff = _cluster_variance_of_mean(x, labels)
    cluster_se = sqrt(cluster_var) if cluster_var != float("inf") else None
    # Conservative union correction avoids assuming temporal and cluster
    # dependence are independent sources of inflation.
    combined_deff = max(temporal_deff, cluster_deff)
    effective_n = min(float(n), max(1.0, n / combined_deff))
    robust_se = max(hac_se, cluster_se) if cluster_se is not None else hac_se
    t_stat = mean(x) / robust_se if robust_se > 0 else None
    return {
        "observations": n,
        "effective_sample_size": effective_n,
        "temporal_design_effect": temporal_deff,
        "cluster_design_effect": cluster_deff,
        "combined_design_effect": combined_deff,
        "cluster_count": cluster_count,
        "cluster_inference_available": cluster_count >= 10,
        "estimated_cluster_icc": icc,
        "hac_max_lag": lag,
        "autocorrelation": acf,
        "hac_standard_error": hac_se,
        "cluster_robust_standard_error": cluster_se,
        "conservative_robust_standard_error": robust_se,
        "dependence_aware_t_statistic": t_stat,
    }


def power_analysis(
    *,
    observed_n: int,
    standard_deviation_bps: float,
    minimum_detectable_effect_bps: float,
    alpha: float = 0.05,
    target_power: float = 0.80,
    temporal_design_effect: float = 1.0,
    cluster_design_effect: float = 1.0,
    cluster_size: float = 1.0,
    intracluster_correlation: float = 0.0,
) -> dict:
    """Normal-approximation sample-size plan, inflated for dependence.

    Inputs are pre-registration assumptions, not estimates silently inferred
    from a future OOS result. MDE and standard deviation are in basis points.
    """
    if not isinstance(observed_n, int) or observed_n < 0:
        raise ValueError("observed_n must be a non-negative integer")
    for name, value in (("standard_deviation_bps", standard_deviation_bps),
                        ("minimum_detectable_effect_bps", minimum_detectable_effect_bps),
                        ("temporal_design_effect", temporal_design_effect),
                        ("cluster_design_effect", cluster_design_effect),
                        ("cluster_size", cluster_size),
                        ("intracluster_correlation", intracluster_correlation)):
        if not isinstance(value, (int, float)) or not __import__("math").isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and non-negative")
    if standard_deviation_bps <= 0 or minimum_detectable_effect_bps <= 0:
        raise ValueError("standard deviation and MDE must be positive")
    if not 0 < alpha < 1 or not 0.5 < target_power < 1:
        raise ValueError("alpha must be in (0,1) and target_power in (0.5,1)")
    if intracluster_correlation > 1:
        raise ValueError("intracluster_correlation must not exceed 1")
    derived_cluster_deff = 1 + max(0.0, cluster_size - 1) * intracluster_correlation
    deff = max(1.0, temporal_design_effect, cluster_design_effect, derived_cluster_deff)
    z_alpha = NormalDist().inv_cdf(1 - alpha / 2)
    z_power = NormalDist().inv_cdf(target_power)
    independent_n = ceil(((z_alpha + z_power) * standard_deviation_bps / minimum_detectable_effect_bps) ** 2)
    required_raw_n = ceil(independent_n * deff)
    effective_n = observed_n / deff if observed_n else 0.0
    return {
        "method": "two_sided_normal_approximation_with_conservative_dependence_inflation",
        "observed_raw_n": observed_n,
        "observed_effective_n": effective_n,
        "independent_required_n": independent_n,
        "dependence_design_effect": deff,
        "required_raw_n": required_raw_n,
        "minimum_detectable_effect_bps": float(minimum_detectable_effect_bps),
        "standard_deviation_bps": float(standard_deviation_bps),
        "alpha": alpha,
        "target_power": target_power,
        "assumptions_preregistered": True,
        "sample_requirement_met": observed_n >= required_raw_n and effective_n >= independent_n,
        "limitations": [
            "normal approximation; use a pre-registered block bootstrap for strongly non-normal returns",
            "design effects are assumptions or diagnostics, not proof of independent observations",
            "do not tune MDE, variance, alpha, or dependence assumptions after inspecting final OOS outcomes",
        ],
    }
