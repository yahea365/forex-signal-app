from datetime import timedelta, datetime, timezone

from app.research.outcome_walk_forward import evaluate_candidate_walk_forward


APPROVED = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"


def row(i, *, family="SCALP", protocol="FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE", status="RESOLVED", net=2.0, provenance=APPROVED):
    decision = f"2026-01-{i+1:02d}T10:00:00Z"
    candidate = {
        "candidate_id": f"wf-{i}", "family": family, "symbol": "EURUSD",
        "timeframe": "M5", "horizon_bars": 2, "decision_time": decision,
        "engine_version": "e1", "scanner_version": "s1", "policy_version": "p1",
        "evaluation_protocol": protocol,
        "feature_provenance": [{
            "feature_name": "price", "source_id": f"src-{i}", "source_sha256": "a" * 64,
            "event_time": decision, "available_at": decision,
            "revision_available_at": decision, "feature_kind": "OBSERVED",
        }],
        "data_provenance": {"status": provenance},
    }
    outcome = None
    if status:
        outcome = {
            "candidate_id": candidate["candidate_id"], "status": status,
            "net_return_bps": net if status == "RESOLVED" else None,
            "direction_correct": net > 0 if status == "RESOLVED" else None,
            "exit_timestamp": f"2026-01-{i+1:02d}T10:05:00Z",
            "resolution_method": protocol,
            "outcome_data_provenance": {"status": provenance},
        }
    return {"candidate": candidate, "outcome": outcome}


def test_evaluates_only_temporal_test_candidates_and_keeps_families_separate():
    rows = [row(i, family="SWING" if i in (6, 8) else "SCALP") for i in range(10)]
    result = evaluate_candidate_walk_forward(rows, n_splits=2, min_train_size=3, test_size=2,
                                              min_eligible_outcomes=1, min_independent_date_clusters=1)
    assert result["status"] == "TEMPORAL_FOLD_OUTCOMES_EVALUATED_DESCRIPTIVELY"
    first, second = result["fold_results"]
    assert first["test_count"] == 2
    assert {g["family"] for g in first["groups"]} == {"SCALP", "SWING"}
    assert all(g["eligible_outcome_count"] == 1 for g in first["groups"])
    assert second["test_count"] == 2
    assert result["automatic_promotion"] == "DISABLED"


def test_excludes_unverified_protocol_mismatch_and_pending_from_metrics():
    rows = [row(i) for i in range(8)]
    rows[6]["outcome"]["outcome_data_provenance"]["status"] = "UNVERIFIED_PROVENANCE"
    rows[7]["outcome"]["resolution_method"] = "OHLC_BRACKET_CONSERVATIVE_V1"
    result = evaluate_candidate_walk_forward(rows, n_splits=1, min_train_size=3, test_size=2,
                                              min_eligible_outcomes=1, min_independent_date_clusters=1)
    group = result["fold_results"][0]["groups"][0]
    assert group["unverified_provenance_count"] == 1
    assert group["invalid_outcome_count"] == 1
    assert group["eligible_outcome_count"] == 0


def test_pending_and_abstention_are_counted_without_fabricated_returns():
    rows = [row(i) for i in range(8)]
    rows[6]["outcome"] = None
    rows[7]["outcome"]["status"] = "ABSTENTION_OUTCOME_RECORDED"
    result = evaluate_candidate_walk_forward(rows, n_splits=1, min_train_size=3, test_size=2,
                                              min_eligible_outcomes=1, min_independent_date_clusters=1)
    group = result["fold_results"][0]["groups"][0]
    assert group["pending_count"] == 1
    assert group["abstention_count"] == 1
    assert group["eligible_outcome_count"] == 0


def test_rejects_missing_temporal_provenance():
    rows = [row(i) for i in range(8)]
    rows[0]["candidate"].pop("feature_provenance")
    try:
        evaluate_candidate_walk_forward(rows, n_splits=1, min_train_size=3, test_size=2)
    except ValueError as exc:
        assert "missing point-in-time feature provenance" in str(exc)
    else:
        raise AssertionError("missing feature provenance was accepted")
