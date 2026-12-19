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
