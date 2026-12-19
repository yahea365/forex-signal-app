def test_autonomy_cycle_api_persists_inventions_and_reports_blocked_evaluation():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.post("/api/research/autonomy/cycle", json={
        "family": "FUTURE_TURNING_POINT",
        "session": "NEW_YORK",
        "regime": "TRANSITION",
        "observed": {"outcomes": {"resolved": 8, "losses": 2}, "effective_n": 7},
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["diagnostic"]["needs"]
    assert payload["inventions_generated"] == 8
    assert payload["persisted_inventions"] == 8
    assert all(x["status"] == "BLOCKED_INSUFFICIENT_EVIDENCE"
               for x in payload["invention_evaluations"])
    assert payload["cycle_status"] == "RESEARCH_ONLY_NO_PRODUCTION_PROMOTION"


def test_chief_decision_api_reads_immutable_snapshot_and_fails_closed():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    base = 1.1
    candles = []
    start = 1767261000
    for i in range(120):
        close = base + i * 0.00001
        candles.append({
            "timestamp": start + i * 300,
            "open": close - 0.000001,
            "high": close + 0.000002,
            "low": close - 0.000002,
            "close": close,
        })
    saved = client.post("/api/research/snapshots", json={
        "symbol": "EURUSD", "timeframe": "M5", "source": "unit-test-provider",
        "source_timestamp": "2026-01-02T00:00:00+00:00",
        "snapshot_id": "chief-decision-api-test", "candles": candles,
    })
    assert saved.status_code == 200
    response = client.post("/api/research/decision/chief-decision-api-test", json={})
    assert response.status_code == 200
    result = response.json()
    assert result["decision_authority"] == "CHIEF_DECISION_ENGINEER_ONLY"
    assert result["final_count"] == 0
    assert all(lane["final_direction"] == "WAIT"
               for lane in result["family_lanes"].values())
