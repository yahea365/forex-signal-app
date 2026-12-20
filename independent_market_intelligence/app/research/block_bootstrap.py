"""Pre-registered circular moving-block bootstrap for mean-return inference.

This is a confirmatory research diagnostic, not a guarantee of strategy
profitability. All bootstrap choices must be frozen before OOS inspection.
"""
from __future__ import annotations

import math
import random
from statistics import mean
from typing import Sequence


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("bootstrap distribution cannot be empty")
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def circular_block_bootstrap_mean(
    returns_bps: Sequence[float],
    *,
    target_bps: float,
    alpha: float,
    replicates: int,
    block_length: int,
    seed: int,
) -> dict:
    """Estimate a one-sided lower confidence bound for mean return.

    Circular blocks preserve local serial structure approximately. The method
    uses a fixed seed for exact reproducibility and requires preregistered
    replicate count/block length. It does not solve multiple testing, regime
    non-stationarity, or data snooping.
    """
    values = [float(value) for value in returns_bps]
    if len(values) < 20 or any(not math.isfinite(value) for value in values):
        raise ValueError("at least 20 finite observations are required")
    if not math.isfinite(target_bps):
        raise ValueError("target_bps must be finite")
    if not 0 < alpha < 0.5:
        raise ValueError("alpha must be in (0, 0.5)")
    if not isinstance(replicates, int) or isinstance(replicates, bool) or replicates < 1000:
        raise ValueError("replicates must be a preregistered integer >= 1000")
    if not isinstance(block_length, int) or isinstance(block_length, bool):
        raise ValueError("block_length must be an integer")
    if block_length < 2 or block_length > max(2, len(values) // 4):
        raise ValueError("block_length must be between 2 and one quarter of sample size")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer frozen in preregistration")

    rng = random.Random(seed)
    n = len(values)
    block_means = []
    for _ in range(replicates):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(values[(start + offset) % n] for offset in range(block_length))
        block_means.append(mean(sample[:n]))

    observed_mean = mean(values)
    lower_bound = _quantile(block_means, alpha)
    # Approximate one-sided test under H0: mean <= target by centering
    # observations at the null boundary before resampling blocks.
    null_centered = [value - observed_mean for value in values]
    null_means = []
    for _ in range(replicates):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(null_centered[(start + offset) % n] for offset in range(block_length))
        null_means.append(mean(sample[:n]))
    observed_excess = observed_mean - target_bps
    p_value = (1 + sum(value >= observed_excess for value in null_means)) / (replicates + 1)
    return {
        "method": "circular_moving_block_bootstrap_percentile_lower_bound_and_centered_null_test",
        "observed_mean_bps": observed_mean,
        "preregistered_target_bps": target_bps,
        "one_sided_alpha": alpha,
        "bootstrap_replicates": replicates,
        "block_length": block_length,
        "seed": seed,
        "lower_confidence_bound_bps": lower_bound,
        "centered_null_one_sided_p_value": p_value,
        "null_hypothesis": "mean_net_return_bps <= preregistered_target_bps",
        "reject_null_at_alpha": p_value <= alpha,
        "target_exceeded_by_lower_bound": lower_bound > target_bps,
        "reproducible": True,
        "limitations": [
            "percentile block bootstrap assumes local dependence structure is reasonably stationary",
            "block length and seed must be preregistered and not selected after OOS inspection",
            "does not correct familywise or cross-method multiple testing",
            "requires independent review and additional robustness checks",
        ],
    }
