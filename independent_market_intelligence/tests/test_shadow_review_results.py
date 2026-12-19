import pytest

from app.research.shadow_review_results import ShadowReviewResults, REQUIRED_CHECKS


def queue_item():
    return {
        "feedback_id": "FB-1", "tool_id": "TOOL-1",
        "comparison_id": "CMP-1", "snapshot_id": "SNAP-1",
    }


def review(verdict="VERIFIED_FOR_EXTENDED_SHADOW"):
    return {
        "review_id": "REVIEW-1", "feedback_id": "FB-1", "tool_id": "TOOL-1",
        "comparison_id": "CMP-1", "snapshot_id": "SNAP-1",
        "reviewer_id": "reviewer-2",
        "independence_attestation": "I attest that I did not create or tune this candidate and independently reviewed its evidence.",
        "verdict": verdict,
        "rationale": "The frozen evaluation was independently reproduced and all listed evidence checks were reviewed.",
        "checks": {key: True for key in REQUIRED_CHECKS},
        "missing_evidence": [],
    }


def test_verified_review_requires_every_check_and_remains_shadow_only(tmp_path):
    store = ShadowReviewResults(str(tmp_path / "reviews.sqlite3"))
    result = store.add(review(), queue_item())
    assert result["status"] == "RECORDED_IMMUTABLY"
    record = store.list()[0]
    assert record["result_status"] == "INDEPENDENT_REVIEW_VERIFIED_EXTENDED_SHADOW_ONLY"
    assert record["operational_promotion"] == "DISABLED"
    assert record["extended_shadow_execution"] == "NOT_AUTHORIZED_BY_THIS_RECORD"


def test_verified_review_rejects_any_failed_check_or_missing_evidence(tmp_path):
    store = ShadowReviewResults(str(tmp_path / "reviews.sqlite3"))
    payload = review()
    payload["checks"]["source_and_license_verified"] = False
    with pytest.raises(ValueError):
        store.add(payload, queue_item())
    payload = review()
    payload["missing_evidence"] = ["SOURCE_LICENSE_REVIEW"]
    with pytest.raises(ValueError):
        store.add(payload, queue_item())


def test_review_must_match_exact_queued_candidate(tmp_path):
    store = ShadowReviewResults(str(tmp_path / "reviews.sqlite3"))
    payload = review()
    payload["snapshot_id"] = "OTHER"
    with pytest.raises(ValueError):
        store.add(payload, queue_item())


def test_insufficient_evidence_requires_explicit_gap_and_records_immutably(tmp_path):
    store = ShadowReviewResults(str(tmp_path / "reviews.sqlite3"))
    payload = review("INSUFFICIENT_EVIDENCE")
    payload["missing_evidence"] = ["SOURCE_LICENSE_REVIEW"]
    result = store.add(payload, queue_item())
    assert result["result_status"] == "BLOCKED_PENDING_MISSING_EVIDENCE"
    assert store.count() == 1


def test_review_retry_is_idempotent_and_content_immutable(tmp_path):
    store = ShadowReviewResults(str(tmp_path / "reviews.sqlite3"))
    payload = review()
    assert store.add(payload, queue_item())["status"] == "RECORDED_IMMUTABLY"
    assert store.add(payload, queue_item())["status"] == "ALREADY_RECORDED"
    payload["rationale"] = "A different review conclusion with new rationale."
    with pytest.raises(ValueError):
        store.add(payload, queue_item())


def test_revise_review_requires_typed_allowlisted_features(tmp_path):
    store = ShadowReviewResults(str(tmp_path / "reviews.sqlite3"))
    payload = review("REVISE")
    payload["required_features"] = ["MOMENTUM_Z", "ATR_PCT"]
    result = store.add(payload, queue_item())
    assert result["status"] == "RECORDED_IMMUTABLY"
    assert store.list()[0]["required_features"] == ["ATR_PCT", "MOMENTUM_Z"]
