"""Moving-block bootstrap inference for ordered financial returns."""
from __future__ import annotations

import random
from math import ceil, isfinite
from statistics import mean, pstdev
from typing import Iterable


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def moving_block_bootstrap_mean(
    values: Iterable[float],
    *,
    block_length: int | None = None,
    n_resamples: int = 999,
    confidence_level: float = 0.95,
    seed: int = 1729,
) -> dict:
    """Circular moving-block bootstrap CI and one-sided H0: mean <= 0 p-value.

    Blocks preserve short-range ordering. The null distribution is generated
    from mean-centered observations; the confidence interval uses raw returns.
    This is a screening approximation, not a substitute for a pre-registered
    model-specific bootstrap design or independent validation.
    """
    sample = [float(value) for value in values]
    n = len(sample)
    if n < 8:
        raise ValueError("at least 8 ordered observations are required")
    if any(not isfinite(value) for value in sample):
        raise ValueError("bootstrap observations must be finite")
    if not isinstance(n_resamples, int) or not 199 <= n_resamples <= 10000:
        raise ValueError("n_resamples must be between 199 and 10000")
    if not 0.5 < confidence_level < 1:
        raise ValueError("confidence_level must be in (0.5, 1)")
    length = block_length if block_length is not None else max(2, ceil(n ** (1 / 3)))
    if not isinstance(length, int) or not 1 <= length <= n:
        raise ValueError("block_length must be an integer in [1, n]")

    rng = random.Random(seed)
    observed = mean(sample)
    centered = [value - observed for value in sample]
    bootstrap_means: list[float] = []
    null_means: list[float] = []
    blocks_needed = ceil(n / length)

    for _ in range(n_resamples):
        raw_draw: list[float] = []
        null_draw: list[float] = []
        for _block in range(blocks_needed):
            start = rng.randrange(n)
            for offset in range(length):
                index = (start + offset) % n
                raw_draw.append(sample[index])
                null_draw.append(centered[index])
        bootstrap_means.append(mean(raw_draw[:n]))
        null_means.append(mean(null_draw[:n]))

    tail_count = sum(value >= observed for value in null_means)
    p_value = (tail_count + 1) / (n_resamples + 1)
    alpha = 1.0 - confidence_level
    return {
        "method": "circular_moving_block_bootstrap",
        "observations": n,
        "block_length": length,
        "resamples": n_resamples,
        "confidence_level": confidence_level,
        "mean": observed,
        "bootstrap_standard_error": pstdev(bootstrap_means),
        "confidence_interval": [
            _percentile(bootstrap_means, alpha / 2),
            _percentile(bootstrap_means, 1 - alpha / 2),
        ],
        "one_sided_p_value": min(1.0, p_value) if observed > 0 else 1.0,
        "null_hypothesis": "mean_return <= 0",
        "seed": seed,
    }
