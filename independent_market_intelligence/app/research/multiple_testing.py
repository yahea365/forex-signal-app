"""Family-wise multiple-testing corrections for research candidate screens."""
from __future__ import annotations

from math import isfinite


def adjust_pvalues(p_values: list[float], method: str = "holm") -> list[float]:
    """Adjust p-values with Holm (FWER) or Benjamini-Hochberg (FDR)."""
    values = [float(value) for value in p_values]
    if any(not isfinite(value) or value < 0 or value > 1 for value in values):
        raise ValueError("p-values must be finite numbers in [0, 1]")
    method = method.lower()
    count = len(values)
    if method not in {"holm", "benjamini-hochberg", "bonferroni"}:
        raise ValueError("method must be holm, benjamini-hochberg, or bonferroni")
    if not count:
        return []

    ordered = sorted(range(count), key=lambda index: values[index])
    adjusted = [1.0] * count
    if method == "bonferroni":
        return [min(1.0,value*count) for value in values]
    if method == "holm":
        running = 0.0
        for rank, index in enumerate(ordered):
            running = max(running, (count - rank) * values[index])
            adjusted[index] = min(1.0, running)
    else:
        running = 1.0
        for reverse_rank in range(count - 1, -1, -1):
            index = ordered[reverse_rank]
            rank = reverse_rank + 1
            running = min(running, values[index] * count / rank)
            adjusted[index] = min(1.0, running)
    return adjusted
