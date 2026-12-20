from datetime import timedelta

import pytest

from app.research.walk_forward import build_walk_forward_folds


def sample(i, *, label_end=None, feature_available=None):
    decision = f"2026-01-{1 + i:02d}T10:00:00Z"
    return {
        "candidate_id": f"c-{i}",
        "family": "SCALP",
        "decision_time": decision,
        "horizon_bars": 2,
        "feature_provenance": [{
            "feature_name": "price", "source_id": f"src-{i}",
            "source_sha256": "a" * 64, "event_time": decision,
            "feature_kind": "OBSERVED",
            "available_at": feature_available or decision,
            "revision_available_at": feature_available or decision,
        }],
        "outcome": ({"status": "RESOLVED", "exit_timestamp": label_end or
                     f"2026-01-{1 + i:02d}T10:05:00Z"} if label_end != "PENDING" else None),
    }


def test_builds_strict_expanding_walk_forward_folds():
    result = build_walk_forward_folds([sample(i) for i in range(10)],
                                      n_splits=2, min_train_size=3, test_size=2)
    assert result["status"] == "SPLITS_BUILT_NOT_PERFORMANCE_EVALUATED"
    assert len(result["folds"]) == 2
    first, second = result["folds"]
    assert first["test_candidate_ids"] == ["c-6", "c-7"]
    assert second["test_candidate_ids"] == ["c-8", "c-9"]
    assert set(first["train_candidate_ids"]).isdisjoint(first["test_candidate_ids"])
    assert set(first["train_candidate_ids"]).issubset(set(second["train_candidate_ids"]))


def test_purges_training_labels_that_overlap_test_start():
    rows = [sample(i) for i in range(8)]
    rows[3]["outcome"]["exit_timestamp"] = "2026-01-07T10:00:00Z"
    result = build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)
    fold = result["folds"][0]
    assert "c-3" in fold["purged_candidate_ids"]
    assert "c-3" not in fold["train_candidate_ids"]


def test_embargo_excludes_recent_pre_test_decisions():
    rows = [sample(i) for i in range(8)]
    result = build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2,
                                      embargo=timedelta(days=2))
    fold = result["folds"][0]
    assert "c-5" in fold["embargoed_candidate_ids"]
    assert "c-5" not in fold["train_candidate_ids"]


def test_unresolved_outcomes_are_not_training_labels_but_remain_testable():
    rows = [sample(i) for i in range(8)]
    rows[0]["outcome"] = None
    result = build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)
    fold = result["folds"][0]
    assert "c-0" not in fold["train_candidate_ids"]
    assert "c-6" in fold["test_candidate_ids"]


def test_rejects_future_available_feature():
    rows = [sample(i) for i in range(8)]
    rows[0]["feature_provenance"][0]["available_at"] = "2026-01-09T10:00:00Z"
    with pytest.raises(ValueError, match="not available at decision_time"):
        build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)


def test_rejects_duplicate_candidate_ids_and_naive_times():
    rows = [sample(i) for i in range(8)]
    rows[1]["candidate_id"] = rows[0]["candidate_id"]
    with pytest.raises(ValueError, match="unique"):
        build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)
    rows = [sample(i) for i in range(8)]
    rows[0]["decision_time"] = "2026-01-01T10:00:00"
    with pytest.raises(ValueError, match="timezone-aware"):
        build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)


def test_requires_enough_unique_timestamps():
    with pytest.raises(ValueError, match="insufficient unique"):
        build_walk_forward_folds([sample(i) for i in range(5)],
                                 n_splits=2, min_train_size=3, test_size=2)


def test_reports_unresolved_training_candidates_and_family_strata():
    rows = [sample(i) for i in range(8)]
    rows[0]["outcome"] = None
    rows[1]["family"] = "SWING"
    rows[6]["family"] = "SWING"
    result = build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)
    fold = result["folds"][0]
    assert fold["unresolved_training_candidate_ids"] == ["c-0"]
    assert fold["unresolved_training_count"] == 1
    assert fold["train_by_family"] == {"SCALP": 4, "SWING": 1}
    assert fold["test_by_family"] == {"SCALP": 1, "SWING": 1}


def test_label_ending_exactly_at_test_start_is_purged():
    rows = [sample(i) for i in range(8)]
    rows[5]["outcome"]["exit_timestamp"] = "2026-01-07T10:00:00Z"
    result = build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)
    fold = result["folds"][0]
    assert "c-5" in fold["purged_candidate_ids"]
    assert "c-5" not in fold["train_candidate_ids"]


def test_rejects_missing_point_in_time_feature_provenance():
    rows = [sample(i) for i in range(8)]
    rows[0].pop("feature_provenance")
    with pytest.raises(ValueError, match="missing point-in-time feature provenance"):
        build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)


def test_rejects_observed_feature_with_future_event_time():
    rows = [sample(i) for i in range(8)]
    rows[0]["feature_provenance"][0]["event_time"] = "2026-01-09T10:00:00Z"
    with pytest.raises(ValueError, match="event_time after decision_time"):
        build_walk_forward_folds(rows, n_splits=1, min_train_size=3, test_size=2)
