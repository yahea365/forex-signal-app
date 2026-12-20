"""Family-wise multiple-testing corrections for research candidate screens."""
from __future__ import annotations

from math import isfinite


def adjust_pvalues(p_values: list[float], method: str = "holm") -> list[float]:
    """Adjust p-values with Holm (FWER) or Benjamini-Hochberg (FDR)."""
    if not isinstance(p_values, list):
        raise ValueError("p-values must be a list of finite numeric values in [0, 1]")
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not isfinite(value) or value < 0 or value > 1 for value in p_values):
        raise ValueError("p-values must be finite numeric values in [0, 1]")
    values = [float(value) for value in p_values]
    if not isinstance(method, str):
        raise ValueError("method must be holm, benjamini-hochberg, or bonferroni")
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


def evaluate_preregistered_family(
    candidates: list[dict],
    *,
    method: str,
    alpha: float,
    expected_family_ids: list[str],
) -> dict:
    """Apply one frozen correction across the complete registered hypothesis family.

    Each candidate must provide family_id, hypothesis_id, p_value and evidence
    digest. Missing or duplicate members fail closed: do not shrink the family
    after seeing results. This utility is research-only.
    """
    import hashlib
    import json
    if not isinstance(alpha, (int, float)) or isinstance(alpha, bool) or not isfinite(alpha) or not 0 < alpha < 0.5:
        raise ValueError("alpha must be finite and in (0, 0.5)")
    if not isinstance(expected_family_ids, list) or not expected_family_ids:
        raise ValueError("complete preregistered hypothesis family is required")
    if len(set(expected_family_ids)) != len(expected_family_ids) or any(
        not isinstance(item, str) or not item.strip() for item in expected_family_ids
    ):
        raise ValueError("expected family IDs must be unique non-empty strings")
    if not isinstance(candidates, list):
        raise ValueError("candidates must be a list")
    observed_ids = []
    p_values = []
    digests = []
    for item in candidates:
        if not isinstance(item, dict):
            raise ValueError("each family result must be an object")
        family_id = item.get("hypothesis_id")
        if family_id not in expected_family_ids:
            raise ValueError("unregistered hypothesis found in result family")
        if family_id in observed_ids:
            raise ValueError("duplicate hypothesis result")
        p = item.get("p_value")
        digest = item.get("evidence_sha256")
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not isfinite(p) or not 0 <= p <= 1:
            raise ValueError("each hypothesis requires a finite p-value in [0,1]")
        if not isinstance(digest, str) or len(digest) != 64 or any(
            char not in "0123456789abcdef" for char in digest.lower()
        ):
            raise ValueError("each result requires an evidence SHA-256 digest")
        observed_ids.append(family_id)
        p_values.append(float(p))
        digests.append(digest.lower())
    if set(observed_ids) != set(expected_family_ids):
        missing = sorted(set(expected_family_ids) - set(observed_ids))
        raise ValueError(f"complete registered family required; missing: {missing}")
    adjusted = adjust_pvalues(p_values, method)
    result_items = []
    for candidate, p, corrected in zip(candidates, p_values, adjusted):
        result_items.append({
            "hypothesis_id": candidate["hypothesis_id"],
            "raw_p_value": p,
            "adjusted_p_value": corrected,
            "reject_null_at_family_alpha": corrected <= alpha,
            "evidence_sha256": candidate["evidence_sha256"].lower(),
        })
    payload = {
        "contract_version": "imi-familywise-assessment-v1",
        "correction_method": method.lower(),
        "family_alpha": float(alpha),
        "registered_family_size": len(expected_family_ids),
        "hypotheses": sorted(expected_family_ids),
        "results": result_items,
        "family_complete": True,
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
    }
    payload["assessment_sha256"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()
    return payload
