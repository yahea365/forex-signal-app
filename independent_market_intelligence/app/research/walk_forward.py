from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.research.temporal_contract import validate_feature_manifest


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a timezone-aware ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware and include a timezone")
    return parsed.astimezone(timezone.utc)


def _feature_records(candidate: dict[str, Any]) -> list[dict[str, Any]]:
    manifest = candidate.get("feature_provenance") or []
    if isinstance(manifest, dict):
        manifest = manifest.get("features", [])
    if not isinstance(manifest, list):
        raise ValueError("feature_provenance must be a list or manifest object")
    return manifest


def _validate_sample(sample: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(sample, dict):
        raise ValueError("each walk-forward sample must be an object")
    candidate = sample.get("candidate", sample)
    if not isinstance(candidate, dict):
        raise ValueError("sample candidate must be an object")
    candidate_id = candidate.get("candidate_id") or sample.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        raise ValueError("candidate_id is required")
    decision = _time(candidate.get("decision_time"), "decision_time")
    features = _feature_records(candidate)
    if not features:
        raise ValueError(f"candidate {candidate_id} is missing point-in-time feature provenance")
    if features:
        try:
            validate_feature_manifest(features, decision.isoformat())
        except ValueError as exc:
            raise ValueError(f"candidate {candidate_id} has invalid point-in-time features: {exc}") from exc
    outcome = sample.get("outcome")
    label_end = None
    if outcome is not None:
        if not isinstance(outcome, dict):
            raise ValueError("outcome must be an object")
        if outcome.get("status") == "RESOLVED":
            label_end = _time(outcome.get("exit_timestamp"), "outcome.exit_timestamp")
            if label_end < decision:
                raise ValueError(f"candidate {candidate_id} outcome ends before decision_time")
    return {
        "candidate_id": candidate_id,
        "decision": decision,
        "label_end": label_end,
        "family": str(candidate.get("family", "UNKNOWN")),
        "horizon": int(candidate.get("horizon_bars", 0) or 0),
    }


def build_walk_forward_folds(
    samples: list[dict[str, Any]],
    *,
    n_splits: int = 3,
    min_train_size: int = 30,
    test_size: int = 10,
    embargo: timedelta = timedelta(0),
) -> dict[str, Any]:
    """Build expanding, strictly chronological folds with purging and a pre-test embargo gap.

    Training labels must have ended strictly before the test interval and training
    decisions inside the embargo window immediately preceding test_start are excluded.
    Test labels are not consulted when assigning samples to a test fold.
    """
    for name, value in (("n_splits", n_splits), ("min_train_size", min_train_size),
                        ("test_size", test_size)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if not isinstance(embargo, timedelta) or embargo < timedelta(0):
        raise ValueError("embargo must be a non-negative timedelta")
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")

    parsed = [_validate_sample(item) for item in samples]
    ids = [item["candidate_id"] for item in parsed]
    if len(set(ids)) != len(ids):
        raise ValueError("candidate_id values must be unique")
    parsed.sort(key=lambda item: (item["decision"], item["candidate_id"]))
    decision_times = sorted({item["decision"] for item in parsed})
    required = min_train_size + n_splits * test_size
    if len(decision_times) < required:
        raise ValueError(
            f"insufficient unique decision timestamps: need at least {required}, "
            f"received {len(decision_times)}"
        )

    # Keep the latest n_splits test windows; earlier observations form the initial train pool.
    first_test_pos = len(decision_times) - n_splits * test_size
    folds = []
    for fold_no in range(n_splits):
        start_pos = first_test_pos + fold_no * test_size
        end_pos = start_pos + test_size
        test_times = set(decision_times[start_pos:end_pos])
        test_start = decision_times[start_pos]
        test_end = decision_times[end_pos - 1]
        embargo_start = test_start - embargo

        train, purged, embargoed, unresolved = [], [], [], []
        test = []
        for item in parsed:
            if item["decision"] in test_times:
                test.append(item["candidate_id"])
                continue
            if item["decision"] >= test_start:
                # Future observations never enter the training side of an expanding split.
                continue
            if item["decision"] >= embargo_start and embargo > timedelta(0):
                embargoed.append(item["candidate_id"])
                continue
            if item["label_end"] is None:
                unresolved.append(item["candidate_id"])
                continue
            if item["label_end"] >= test_start:
                purged.append(item["candidate_id"])
                continue
            train.append(item["candidate_id"])

        train_unique_times = {item["decision"] for item in parsed
                              if item["candidate_id"] in set(train)}
        test_unique_times = {item["decision"] for item in parsed
                             if item["candidate_id"] in set(test)}
        if len(train_unique_times) < min_train_size:
            raise ValueError(
                f"fold {fold_no + 1} has only {len(train_unique_times)} eligible unique "
                f"training timestamps after purge/embargo; minimum is {min_train_size}"
            )
        folds.append({
            "fold": fold_no + 1,
            "train_candidate_ids": train,
            "test_candidate_ids": test,
            "purged_candidate_ids": purged,
            "embargoed_candidate_ids": embargoed,
            "unresolved_training_candidate_ids": unresolved,
            "train_by_family": {
                family: sum(1 for item in parsed
                            if item["candidate_id"] in set(train) and item["family"] == family)
                for family in sorted({item["family"] for item in parsed
                                      if item["candidate_id"] in set(train)})
            },
            "test_by_family": {
                family: sum(1 for item in parsed
                            if item["candidate_id"] in set(test) and item["family"] == family)
                for family in sorted({item["family"] for item in parsed
                                      if item["candidate_id"] in set(test)})
            },
            "train_count": len(train),
            "test_count": len(test),
            "train_unique_decision_timestamps": len(train_unique_times),
            "test_unique_decision_timestamps": len(test_unique_times),
            "purged_count": len(purged),
            "embargoed_count": len(embargoed),
            "unresolved_training_count": len(unresolved),
            "test_start": test_start.isoformat(),
            "test_end": test_end.isoformat(),
            "training_label_cutoff_exclusive": test_start.isoformat(),
            "embargo_start_inclusive": embargo_start.isoformat(),
            "train_decision_max_exclusive": test_start.isoformat(),
            "test_decision_min_inclusive": test_start.isoformat(),
            "test_decision_max_inclusive": test_end.isoformat(),
        })

    return {
        "protocol": "EXPANDING_WALK_FORWARD_PURGED_EMBARGOED_V1",
        "status": "SPLITS_BUILT_NOT_PERFORMANCE_EVALUATED",
        "sample_count": len(parsed),
        "unique_decision_timestamps": len(decision_times),
        "n_splits": n_splits,
        "min_train_size": min_train_size,
        "test_size_unique_timestamps": test_size,
        "embargo_seconds": embargo.total_seconds(),
        "folds": folds,
        "limitations": [
            "This function constructs temporal partitions only; it does not fit models or calculate performance.",
            "Unresolved outcomes cannot enter training but may remain in test partitions.",
            "The embargo is a pre-test decision-time gap; purging separately removes labels ending at or after test_start.",
            "Fold metrics require a separate evaluator and must preserve family, symbol, horizon and engine-version strata.",
            "No automatic approval, promotion, signal emission or trading is performed.",
        ],
    }
