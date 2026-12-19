from fastapi.testclient import TestClient

from app.main import app


def test_shadow_review_api_requires_queued_item_and_persists_result(monkeypatch):
    from app.main import SHADOW_REVIEW_QUEUE, SHADOW_REVIEW_RESULTS
    queued = {
        "feedback_id": "API-FB-1", "tool_id": "API-TOOL-1",
        "comparison_id": "API-CMP-1", "snapshot_id": "API-SNAP-1",
    }
    monkeypatch.setattr(SHADOW_REVIEW_QUEUE, "list", lambda limit: [queued])
    monkeypatch.setattr(SHADOW_REVIEW_RESULTS, "add", lambda record, queue_item: {
        "review_id": record["review_id"], "status": "RECORDED_IMMUTABLY",
        "result_status": "INDEPENDENT_REVIEW_VERIFIED_EXTENDED_SHADOW_ONLY",
    })
    client = TestClient(app)
    response = client.post("/api/research/shadow-review-queue/API-FB-1/reviews", json={
        "review_id": "API-REVIEW-1", "feedback_id": "API-FB-1",
        "tool_id": "API-TOOL-1", "comparison_id": "API-CMP-1",
        "snapshot_id": "API-SNAP-1", "reviewer_id": "reviewer-2",
        "independence_attestation": "I attest that I did not create this candidate and independently reviewed its evidence.",
        "verdict": "VERIFIED_FOR_EXTENDED_SHADOW",
        "rationale": "I independently reproduced the frozen evaluation and verified all evidence sources.",
        "checks": {
            "reproduced_frozen_oos": True, "source_and_license_verified": True,
            "costs_verified": True, "calibration_verified": True,
            "temporal_stability_verified": True, "multiple_testing_reviewed": True,
            "leakage_and_overlap_checked": True,
        },
        "missing_evidence": [],
    })
    assert response.status_code == 200
    assert response.json()["result_status"] == "INDEPENDENT_REVIEW_VERIFIED_EXTENDED_SHADOW_ONLY"


def test_shadow_review_api_rejects_unqueued_candidate(monkeypatch):
    from app.main import SHADOW_REVIEW_QUEUE
    monkeypatch.setattr(SHADOW_REVIEW_QUEUE, "list", lambda limit: [])
    client = TestClient(app)
    response = client.post("/api/research/shadow-review-queue/UNKNOWN/reviews", json={})
    assert response.status_code == 404


def test_shadow_review_revise_routes_to_fresh_snapshot_inventor(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.main import (SHADOW_REVIEW_RESULTS, SHADOW_REVIEW_QUEUE, SNAPSHOTS,
                          RESEARCH_NEEDS, TOOL_HYPOTHESES)

    start = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
    candles = []
    for i in range(130):
        close = 1.10 + i * 0.0001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close - 0.00005, "high": close + 0.0001,
            "low": close - 0.0001, "close": close,
        })
    snapshot = {
        "snapshot_id": "DEV-SNAPSHOT", "symbol": "EURUSD", "timeframe": "M5",
        "source": "FIXTURE", "source_timestamp": candles[-1]["timestamp"],
        "checksum_sha256": "d" * 64, "candles": candles,
    }
    review = {
        "review_id": "REVISE-1", "feedback_id": "FB-ORIGINAL",
        "tool_id": "PARENT-TOOL", "comparison_id": "CMP-ORIGINAL",
        "snapshot_id": "FROZEN-OOS-SNAPSHOT", "verdict": "REVISE",
        "required_features": ["MOMENTUM_Z", "ATR_PCT", "EMA_ALIGNMENT"],
        "missing_evidence": [],
    }
    queued = {
        "feedback_id": "FB-ORIGINAL", "tool_id": "PARENT-TOOL",
        "comparison_id": "CMP-ORIGINAL", "snapshot_id": "FROZEN-OOS-SNAPSHOT",
        "context": {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
                    "market_regime": "TRENDING", "timeframe": "M5"},
    }
    monkeypatch.setattr(SHADOW_REVIEW_RESULTS, "get", lambda review_id: review)
    monkeypatch.setattr(SHADOW_REVIEW_QUEUE, "list", lambda limit: [queued])
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: snapshot if snapshot_id == "DEV-SNAPSHOT" else None)
    monkeypatch.setattr(RESEARCH_NEEDS, "add_report", lambda report: {
        "received": len(report["needs"]), "inserted": len(report["needs"])})
    monkeypatch.setattr(TOOL_HYPOTHESES, "add_many", lambda proposals: {
        "received": len(proposals), "inserted": len(proposals)})

    client = TestClient(app)
    response = client.post("/api/research/shadow-review-results/REVISE-1/revision-proposals",
                           json={"snapshot_id": "DEV-SNAPSHOT",
                                 "timestamp_semantics": "BAR_CLOSE"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "REVISION_HYPOTHESES_PROPOSED"
    assert body["market_feature_evidence"]["snapshot_id"] == "DEV-SNAPSHOT"
    assert body["need_report"]["persisted_prior_need_count"] == 1
    assert body["fresh_preregistration_required"] is True
    assert body["evaluation"] == "NOT_RUN"
    assert body["trade_execution"] == "DISABLED"


def test_shadow_review_revision_cannot_reuse_frozen_oos_snapshot(monkeypatch):
    from app.main import SHADOW_REVIEW_RESULTS
    monkeypatch.setattr(SHADOW_REVIEW_RESULTS, "get", lambda review_id: {
        "review_id": review_id, "feedback_id": "FB-1", "snapshot_id": "SAME-SNAPSHOT",
        "verdict": "REVISE", "missing_evidence": [],
        "required_features": ["MOMENTUM_Z"],
    })
    client = TestClient(app)
    response = client.post("/api/research/shadow-review-results/R-1/revision-proposals",
                           json={"snapshot_id": "SAME-SNAPSHOT",
                                 "timestamp_semantics": "BAR_CLOSE"})
    assert response.status_code == 422
