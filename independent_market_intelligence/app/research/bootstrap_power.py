"""Empirical prospective power using circular moving-block resampling.

The pilot series must be independent of the final confirmatory OOS sample.
The method estimates power under an additive location-shift alternative.
It is a planning sensitivity analysis, not a guarantee of future power.
"""
from __future__ import annotations

import random
from math import ceil, isfinite, sqrt
from statistics import mean


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lo = int(position)
    hi = min(lo + 1, len(ordered) - 1)
    weight = position - lo
    return ordered[lo] * (1.0 - weight) + ordered[hi] * weight


def _candidate_sizes(max_sample_size: int) -> list[int]:
    base = [8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256,
            384, 512, 768, 1024, 1536, 2048, 3072, 4096, 5000]
    return sorted({min(max_sample_size, n) for n in base
                   if n <= max_sample_size} | {max_sample_size})


def _bootstrap_means(centered: list[float], sample_size: int,
                     block_length: int, resamples: int, seed: int) -> list[float]:
    n = len(centered)
    prefix = [0.0]
    for value in centered:
        prefix.append(prefix[-1] + value)
    rng = random.Random(seed)
    draws = []
    for _ in range(resamples):
        total = 0.0
        remaining = sample_size
        while remaining:
            start = rng.randrange(n)
            take = min(block_length, remaining)
            end = start + take
            if end <= n:
                total += prefix[end] - prefix[start]
            else:
                total += (prefix[n] - prefix[start]) + prefix[end - n]
            remaining -= take
        draws.append(total / sample_size)
    return draws


def bootstrap_power_analysis(
    pilot_returns_bps: list[float],
    *,
    minimum_detectable_effect_bps: float,
    alpha: float = 0.05,
    target_power: float = 0.80,
    block_length: int | None = None,
    n_resamples: int = 1999,
    max_sample_size: int = 5000,
    seed: int = 20261219,
) -> dict:
    """Estimate two-sided power using centered circular block-bootstrap means."""
    if not isinstance(pilot_returns_bps, (list, tuple)) or len(pilot_returns_bps) < 20:
        raise ValueError("at least 20 independent pilot return observations are required")
    pilot = [float(value) for value in pilot_returns_bps]
    if any(not isfinite(value) for value in pilot):
        raise ValueError("pilot returns must be finite")
    if not isinstance(minimum_detectable_effect_bps, (int, float)) or isinstance(minimum_detectable_effect_bps, bool) or not isfinite(minimum_detectable_effect_bps) or minimum_detectable_effect_bps <= 0:
        raise ValueError("minimum_detectable_effect_bps must be finite and positive")
    if not isinstance(alpha, (int, float)) or isinstance(alpha, bool) or not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    if not isinstance(target_power, (int, float)) or isinstance(target_power, bool) or not 0.5 < target_power < 1:
        raise ValueError("target_power must be in (0.5, 1)")
    if not isinstance(n_resamples, int) or isinstance(n_resamples, bool) or not 499 <= n_resamples <= 10000:
        raise ValueError("n_resamples must be between 499 and 10000")
    if not isinstance(max_sample_size, int) or isinstance(max_sample_size, bool) or not 20 <= max_sample_size <= 20000:
        raise ValueError("max_sample_size must be between 20 and 20000")
    length = block_length if block_length is not None else max(2, ceil(len(pilot) ** (1 / 3)))
    if not isinstance(length, int) or isinstance(length, bool) or not 1 <= length <= len(pilot):
        raise ValueError("block_length must be an integer within the pilot series")
    center = mean(pilot)
    residuals = [value - center for value in pilot]
    if sum(value * value for value in residuals) <= 1e-18:
        raise ValueError("pilot returns must have non-zero variance")

    results = []
    required = None
    for sample_size in _candidate_sizes(max_sample_size):
        null_draws = _bootstrap_means(
            residuals, sample_size, length, n_resamples,
            seed + sample_size * 7919,
        )
        critical = _quantile([abs(value) for value in null_draws], 1.0 - alpha)
        effect = float(minimum_detectable_effect_bps)
        power = sum(abs(value + effect) > critical for value in null_draws) / n_resamples
        mc_se = sqrt(power * (1.0 - power) / n_resamples)
        row = {
            "sample_size": sample_size,
            "estimated_power": power,
            "monte_carlo_standard_error": mc_se,
            "two_sided_null_critical_value_bps": critical,
        }
        results.append(row)
        if required is None and power >= target_power:
            required = sample_size
            break

    return {
        "method": "two_sided_circular_moving_block_bootstrap_power_location_shift",
        "pilot_observations": len(pilot),
        "pilot_mean_bps": center,
        "pilot_standard_deviation_bps": sqrt(sum(value * value for value in residuals) / len(residuals)),
        "minimum_detectable_effect_bps": float(minimum_detectable_effect_bps),
        "alpha": float(alpha),
        "target_power": float(target_power),
        "block_length": length,
        "resamples_per_sample_size": n_resamples,
        "seed": seed,
        "tested_sample_sizes": results,
        "estimated_required_raw_n": required,
        "status": "TARGET_REACHED_ON_TESTED_GRID" if required is not None else "TARGET_NOT_REACHED_WITHIN_MAX_SAMPLE_SIZE",
        "limitations": [
            "pilot returns must be independent of the final confirmatory OOS sample",
            "power is estimated under an additive location-shift alternative and a stationary circular-block resampling assumption",
            "the tested sample-size grid gives an approximate requirement, not an exact minimum",
            "Monte Carlo error and pilot-sample uncertainty remain; report sensitivity to block length and pilot window",
            "this planning result does not validate a strategy or authorize method promotion",
        ],
    }
