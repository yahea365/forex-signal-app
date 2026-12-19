"""Deterministic cluster bootstrap intervals for descriptive event studies."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from statistics import mean
from typing import Iterable


def cluster_bootstrap_mean(
    observations: Iterable[dict],
    *,
    cluster_key: str = "cluster_id",
    value_key: str = "value",
    confidence_level: float = 0.95,
    replicates: int = 2000,
    minimum_clusters: int = 10,
    seed: int = 1729,
) -> dict:
    """Percentile CI resampling whole clusters, preserving within-cluster dependence.

    This is descriptive uncertainty estimation, not a causal test. Clusters must
    be defined before inspecting outcomes (the event-study caller uses UTC date).
    """
    if not isinstance(replicates, int) or isinstance(replicates, bool) or not 500 <= replicates <= 20000:
        raise ValueError("replicates must be an integer from 500 to 20000")
    if not isinstance(minimum_clusters, int) or isinstance(minimum_clusters, bool) or minimum_clusters < 2:
        raise ValueError("minimum_clusters must be an integer of at least 2")
    if not isinstance(confidence_level, (int, float)) or isinstance(confidence_level, bool):
        raise ValueError("confidence_level must be numeric")
    confidence_level = float(confidence_level)
    if not math.isfinite(confidence_level) or not 0.8 <= confidence_level <= 0.99:
        raise ValueError("confidence_level must be between 0.80 and 0.99")
    groups: dict[str, list[float]] = defaultdict(list)
    received = 0
    for row in observations:
        if not isinstance(row, dict):
            raise ValueError("each observation must be an object")
        cluster = row.get(cluster_key)
        value = row.get(value_key)
        if cluster is None or not str(cluster).strip():
            raise ValueError("cluster identifiers are required")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError("observation values must be finite numbers")
        groups[str(cluster)].append(float(value))
        received += 1
    cluster_ids = sorted(groups)
    count = len(cluster_ids)
    if count < minimum_clusters:
        return {
            "status": "INSUFFICIENT_INDEPENDENT_CLUSTERS",
            "observation_count": received,
            "cluster_count": count,
            "minimum_clusters": minimum_clusters,
            "confidence_level": confidence_level,
            "mean": mean([v for values in groups.values() for v in values]) if received else None,
            "lower": None,
            "upper": None,
            "method": "PERCENTILE_CLUSTER_BOOTSTRAP",
            "resampling_unit": cluster_key,
        }
    point_values = [v for values in groups.values() for v in values]
    point = mean(point_values)
    rng = random.Random(seed)
    samples = []
    for _ in range(replicates):
        selected = [cluster_ids[rng.randrange(count)] for _ in range(count)]
        draw = [value for cluster in selected for value in groups[cluster]]
        samples.append(mean(draw))
    samples.sort()
    alpha = (1.0 - confidence_level) / 2.0

    def percentile(p: float) -> float:
        position = (len(samples) - 1) * p
        low = int(math.floor(position))
        high = int(math.ceil(position))
        if low == high:
            return samples[low]
        weight = position - low
        return samples[low] * (1.0 - weight) + samples[high] * weight

    return {
        "status": "ESTIMATED",
        "observation_count": received,
        "cluster_count": count,
        "minimum_clusters": minimum_clusters,
        "confidence_level": confidence_level,
        "mean": point,
        "lower": percentile(alpha),
        "upper": percentile(1.0 - alpha),
        "replicates": replicates,
        "seed": seed,
        "method": "PERCENTILE_CLUSTER_BOOTSTRAP",
        "resampling_unit": cluster_key,
        "interpretation": "DESCRIPTIVE_INTERVAL_NOT_CAUSAL_OR_MULTIPLICITY_ADJUSTED",
    }
