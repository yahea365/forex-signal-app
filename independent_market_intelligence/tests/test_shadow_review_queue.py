import pytest

from app.research.shadow_review_queue import ShadowReviewQueue, QUALIFIED


def fixtures():
    feedback = {
        "feedback_id": "FB-SHADOW-1", "verdict": "ACCEPT_FOR_SHADOW_REVIEW",
        "tool_id": "IMI-CANDIDATE-1", "need_id": "NEED-1",
        "evaluation_id": "CMP-1", "snapshot_id": "SNAP-1",
        "context": {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON"},
    }
    protocol = {
        "comparison_id": "CMP-1", "snapshot_id": "SNAP-1",
        "candidate_spec": {"tool_id": "IMI-CANDIDATE-1", "dsl_version": "imi-tool-dsl-v1"},
    }
    evaluation = {"status": QUALIFIED, "tqi_score": 81.2}
    return feedback, protocol, evaluation


def test_only_qualified_frozen_candidate_can_be_queued(tmp_path):
    queue = ShadowReviewQueue(str(tmp_path / "shadow.sqlite3"))
    feedback, protocol, evaluation = fixtures()
    result = queue.enqueue(feedback, protocol, evaluation)
    assert result["status"] == "QUEUED_FOR_INDEPENDENT_SHADOW_REVIEW"
    row = queue.list()[0]
    assert row["queue_status"] == "AWAITING_INDEPENDENT_SHADOW_REVIEW"
    assert row["operational_promotion"] == "DISABLED"
    assert row["trade_execution"] == "DISABLED"


def test_queue_rejects_nonqualified_or_mismatched_evidence(tmp_path):
    queue = ShadowReviewQueue(str(tmp_path / "shadow.sqlite3"))
    feedback, protocol, evaluation = fixtures()
    with pytest.raises(ValueError):
        queue.enqueue(feedback, protocol, {"status": "NOT_QUALIFIED"})
    protocol["snapshot_id"] = "OTHER-SNAPSHOT"
    with pytest.raises(ValueError):
        queue.enqueue(feedback, protocol, evaluation)


def test_queue_is_immutable_and_idempotent(tmp_path):
    queue = ShadowReviewQueue(str(tmp_path / "shadow.sqlite3"))
    feedback, protocol, evaluation = fixtures()
    assert queue.enqueue(feedback, protocol, evaluation)["status"] == "QUEUED_FOR_INDEPENDENT_SHADOW_REVIEW"
    assert queue.enqueue(feedback, protocol, evaluation)["status"] == "ALREADY_QUEUED"
    feedback["tool_id"] = "OTHER-TOOL"
    with pytest.raises(ValueError):
        queue.enqueue(feedback, protocol, evaluation)
    assert queue.count() == 1
