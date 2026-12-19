from fastapi.testclient import TestClient

from app.main import app



from datetime import datetime, timedelta, timezone


def revision_snapshot():
    start = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
    candles = []
    for i in range(130):
        close = 1.10 + i * 0.0001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close - 0.00005, "high": close + 0.0001,
            "low": close - 0.0001, "close": close, "spread_bps": 1.0,
        })
    return {
        "snapshot_id": "REVISION-SNAPSHOT", "symbol": "EURUSD", "timeframe": "M5",
        "source": "UNIT_TEST_FIXTURE", "source_timestamp": candles[-1]["timestamp"],
        "checksum_sha256": "c" * 64, "candles": candles,
    }

def observation(index=0):
    return {
        "family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
        "market_regime_at_issue": "TRENDING", "timeframe": "M5",
        "accepted": True, "outcome": "WIN", "net_return_bps": 3.0,
    }


def feedback_payload(verdict="REVISE", feedback_id="API-FB-1"):
    return {
        "feedback_id": feedback_id,
        "evaluator_id": "independent-reviewer",
        "independence_attestation": "I attest that this review is independent of the inventor and candidate author.",
        "tool_id": "IMI-PARENT-TOOL",
        "need_id": "NEED-API-1",
        "evaluation_id": "EVAL-API-1",
        "snapshot_id": "SNAP-API-1",
        "context": {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
                    "market_regime": "TRENDING", "timeframe": "M5"},
        "verdict": verdict,
        "rationale": "A different allow-listed composition is required before this hypothesis can proceed.",
        "required_features": ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS"],
        "missing_evidence": [],
    }


def test_need_detector_api_uses_persisted_outcomes(monkeypatch):
    from app.main import PERFORMANCE_MEMORY
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: [observation(i) for i in range(100)])
    client = TestClient(app)
    response = client.post("/api/research/need-detector", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["observation_source"] == "PERSISTED_APPEND_ONLY_PERFORMANCE_MEMORY"
    assert body["evidence_observation_count"] == 100
    assert body["policy"]["automatic_promotion"] is False


def test_need_driven_inventor_api_generates_hypothesis_only(monkeypatch):
    from app.main import PERFORMANCE_MEMORY
    rows = [observation(i) for i in range(100)]
    rows += [{**observation(), "accepted": False, "outcome": "REJECTED_TP",
              "net_return_bps": 0.0} for _ in range(6)]
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: rows)
    client = TestClient(app)
    response = client.post("/api/research/need-driven-inventor", json={
        "available_features": ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE",
                               "SPREAD_BPS", "EMA_ALIGNMENT", "ATR_PCT", "RANGE_COMPRESSION"],
    })
    assert response.status_code == 200
    body = response.json()
    assert body["invention"]["proposal_count"] >= 1
    assert all(x["status"] == "HYPOTHESIS_ONLY" for x in body["invention"]["proposals"])
    assert body["hypothesis_event_storage"]["inserted"] == body["invention"]["proposal_count"]
    need_id = body["need_report"]["needs"][0]["need_id"]
    stored = client.get("/api/research/tool-hypotheses", params={"need_id": need_id})
    assert stored.status_code == 200
    assert len(stored.json()["items"]) == body["invention"]["proposal_count"]
    assert body["trade_execution"] == "DISABLED"


def test_feedback_api_routes_revision_and_rejects_duplicate_parent_fingerprint(monkeypatch):
    from app.main import TOOL_COMPARISONS, SNAPSHOTS
    snap = revision_snapshot()
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: snap if snapshot_id == "REVISION-SNAPSHOT" else None)
    monkeypatch.setattr(TOOL_COMPARISONS, "get", lambda comparison_id: (
        {"candidate_spec": {"tool_id": "IMI-PARENT-TOOL"}, "snapshot_id": "SNAP-API-1"},
        {"status": "NOT_QUALIFIED"},
    ))
    client = TestClient(app)
    recorded = client.post("/api/research/evaluator-feedback", json=feedback_payload())
    assert recorded.status_code == 200
    assert recorded.json()["status"] == "RECORDED_IMMUTABLY"
    revised = client.post("/api/research/evaluator-feedback/API-FB-1/revision-proposals",
                          json={"snapshot_id": "REVISION-SNAPSHOT",
                                "timestamp_semantics": "BAR_CLOSE"})
    assert revised.status_code == 200
    body = revised.json()
    assert body["status"] == "REVISION_HYPOTHESES_PROPOSED"
    assert body["fresh_preregistration_required"] is True
    assert body["caller_supplied_feature_list_used"] is False
    assert body["feature_evidence"]["snapshot_id"] == "REVISION-SNAPSHOT"
    assert body["hypothesis_event_storage"]["inserted"] == body["invention"]["proposal_count"]
    assert all(x["version_lineage"]["version"] == 2 for x in body["invention"]["proposals"])


def test_rejected_feedback_cannot_be_routed_to_revision(monkeypatch):
    from app.main import TOOL_COMPARISONS
    monkeypatch.setattr(TOOL_COMPARISONS, "get", lambda comparison_id: (
        {"candidate_spec": {"tool_id": "IMI-PARENT-TOOL"}, "snapshot_id": "SNAP-API-1"},
        {"status": "NOT_QUALIFIED"},
    ))
    client = TestClient(app)
    payload = feedback_payload(verdict="REJECT", feedback_id="API-FB-REJECT")
    payload["required_features"] = []
    response = client.post("/api/research/evaluator-feedback", json=payload)
    assert response.status_code == 200
    revision = client.post("/api/research/evaluator-feedback/API-FB-REJECT/revision-proposals",
                           json={"available_features": ["MOMENTUM_Z"]})
    assert revision.status_code == 409


def test_performance_memory_write_triggers_bounded_event_driven_need_scan(monkeypatch):
    from app.main import PERFORMANCE_MEMORY, RESEARCH_NEEDS
    persisted = [{**observation(), "outcome": "LOSS", "net_return_bps": -2.0}
                 for _ in range(100)]
    monkeypatch.setattr(PERFORMANCE_MEMORY, "add_many",
                        lambda rows: {"received": len(rows), "inserted": len(rows),
                                      "duplicates_ignored": 0})
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: persisted)
    captured = {}
    def capture_report(report):
        captured["report"] = report
        return {"received": len(report["needs"]), "inserted": len(report["needs"]),
                "duplicates_ignored": 0}
    monkeypatch.setattr(RESEARCH_NEEDS, "add_report", capture_report)
    client = TestClient(app)
    response = client.post("/api/research/performance-memory", json={
        "observations": [observation()], "min_sample": 100,
    })
    assert response.status_code == 200
    body = response.json()
    assert any(n["need_type"] == "NEGATIVE_NET_ECONOMICS"
               for n in body["automatic_need_detection"]["needs"])
    assert captured["report"]["mode"] == "DETERMINISTIC_RESEARCH_NEED_DETECTION"


def test_bounded_autonomous_cycle_api_respects_budget_and_never_evaluates(monkeypatch):
    from app.main import PERFORMANCE_MEMORY
    rows = [observation(i) for i in range(100)]
    rows += [{**observation(), "accepted": False, "outcome": "REJECTED_TP",
              "net_return_bps": 0.0} for _ in range(6)]
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: rows)
    client = TestClient(app)
    response = client.post("/api/research/autonomous-cycle", json={
        "available_features": ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE",
                               "SPREAD_BPS", "EMA_ALIGNMENT", "ATR_PCT", "RANGE_COMPRESSION"],
    })
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "BOUNDED_EVENT_TRIGGERED_RESEARCH_CYCLE"
    assert body["budgets"]["max_needs"] == 20
    assert body["budgets"]["max_candidates_per_need"] == 2
    assert body["budgets"]["actual_proposals"] <= 40
    assert body["hypothesis_event_storage"]["received"] == body["budgets"]["actual_proposals"]
    assert body["evaluation"] == "NOT_RUN"
    assert body["automatic_promotion"] == "DISABLED"


def test_accept_feedback_requires_actual_qualified_frozen_evaluation(monkeypatch):
    from app.main import TOOL_COMPARISONS
    client = TestClient(app)
    payload = feedback_payload(verdict="ACCEPT_FOR_SHADOW_REVIEW",
                               feedback_id="API-FB-ACCEPT")
    payload["required_features"] = []
    monkeypatch.setattr(TOOL_COMPARISONS, "get", lambda comparison_id: (
        {"candidate_spec": {"tool_id": "IMI-PARENT-TOOL"}, "snapshot_id": "SNAP-API-1"},
        {"status": "NOT_QUALIFIED"},
    ))
    blocked = client.post("/api/research/evaluator-feedback", json=payload)
    assert blocked.status_code == 422
    monkeypatch.setattr(TOOL_COMPARISONS, "get", lambda comparison_id: (
        {"candidate_spec": {"tool_id": "IMI-PARENT-TOOL"}, "snapshot_id": "SNAP-API-1"},
        {"status": "QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW"},
    ))
    accepted = client.post("/api/research/evaluator-feedback", json=payload)
    assert accepted.status_code == 200
    assert accepted.json()["next_action"] == "QUEUE_INDEPENDENT_SHADOW_REVIEW_ONLY"
    assert accepted.json()["shadow_review_queue"]["status"] == "QUEUED_FOR_INDEPENDENT_SHADOW_REVIEW"
    queue = client.get("/api/research/shadow-review-queue")
    assert queue.status_code == 200
    assert any(item["feedback_id"] == "API-FB-ACCEPT" for item in queue.json()["items"])
