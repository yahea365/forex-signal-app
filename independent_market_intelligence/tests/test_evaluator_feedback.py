import pytest

from app.research.evaluator_feedback import EvaluatorFeedbackStore


def feedback(verdict="REVISE", **overrides):
    record = {
        "feedback_id": "FB-001",
        "evaluator_id": "independent-reviewer-1",
        "independence_attestation": "I attest this review was performed independently from the inventor and candidate author.",
        "tool_id": "IMI-TOOL-001",
        "need_id": "NEED-001",
        "evaluation_id": "EVAL-001",
        "snapshot_id": "SNAP-001",
        "context": {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
                    "market_regime": "TRENDING", "timeframe": "M5"},
        "verdict": verdict,
        "rationale": "The current hypothesis requires a clearly specified improvement before it can proceed.",
        "required_features": ["WICK_REJECTION"],
        "missing_evidence": [],
    }
    record.update(overrides)
    return record


def test_feedback_is_immutable_and_idempotent(tmp_path):
    store = EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3"))
    first = store.add(feedback())
    second = store.add(feedback())
    assert first["status"] == "RECORDED_IMMUTABLY"
    assert second["status"] == "ALREADY_RECORDED"
    assert store.get("FB-001")["verdict"] == "REVISE"
    changed = feedback(rationale="A materially different reviewer conclusion is now supplied.")
    with pytest.raises(ValueError, match="different immutable content"):
        store.add(changed)


def test_accept_requires_qualified_tqi_status_and_no_missing_evidence(tmp_path):
    store = EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3"))
    with pytest.raises(ValueError, match="qualifying TQI"):
        store.add(feedback("ACCEPT_FOR_SHADOW_REVIEW"))
    accepted = feedback("ACCEPT_FOR_SHADOW_REVIEW",
        tqi_status="QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW",
        required_features=[], missing_evidence=[])
    assert store.add(accepted)["verdict"] == "ACCEPT_FOR_SHADOW_REVIEW"


def test_revise_requires_explicit_changes_or_evidence_gap(tmp_path):
    store = EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3"))
    with pytest.raises(ValueError, match="explicit feature changes"):
        store.add(feedback("REVISE", required_features=[], missing_evidence=[]))


def test_insufficient_evidence_requires_a_named_gap(tmp_path):
    store = EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3"))
    with pytest.raises(ValueError, match="missing_evidence"):
        store.add(feedback("INSUFFICIENT_EVIDENCE", required_features=[], missing_evidence=[]))
    stored = store.add(feedback("INSUFFICIENT_EVIDENCE", required_features=[],
                                missing_evidence=["OOS_SAMPLE"]))
    assert stored["next_action"] == "REQUEST_MISSING_EVIDENCE_NO_INVENTION"


def test_reject_is_logged_without_automatic_reinvention(tmp_path):
    store = EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3"))
    stored = store.add(feedback("REJECT", required_features=[], missing_evidence=[]))
    assert stored["next_action"] == "LOG_REJECTION_AND_BLOCK_DUPLICATE_REINVENTION"
    assert store.rejected_tool_ids() == {"IMI-TOOL-001"}


def test_unknown_feature_and_unknown_missing_evidence_are_rejected(tmp_path):
    store = EvaluatorFeedbackStore(str(tmp_path / "feedback.sqlite3"))
    with pytest.raises(ValueError, match="unsupported feature"):
        store.add(feedback(required_features=["UNSAFE"]))
    with pytest.raises(ValueError, match="unsupported evidence"):
        store.add(feedback("INSUFFICIENT_EVIDENCE", required_features=[],
                           missing_evidence=["UNKNOWN_GAP"]))
