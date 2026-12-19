from fastapi.testclient import TestClient

from app.main import app


def test_session_tool_challenger_api_returns_global_holm_review_only_result():
    client = TestClient(app)
    observations = []
    for index in range(120):
        common = {
            "family": "SCALP",
            "symbol": "EURUSD",
            "session": "LONDON",
            "market_regime_at_issue": "TRENDING",
            "timeframe": "M5",
            "evaluation_case_id": f"CASE-{index}",
            "oos_fold_id": f"FOLD-{index // 40 + 1}",
            "is_oos": True,
            "preregistration_id": "PR-API-1",
            "data_snapshot_id": "SNAP-API-1",
            "closed_at": "2026-12-19T10:00:00+00:00",
        }
        observations.append({
            **common, "tool_id": "BASE", "tool_role": "CHAMPION",
            "net_return_bps": 1.0,
        })
        observations.append({
            **common, "tool_id": "CHALLENGER", "tool_role": "CHALLENGER",
            "net_return_bps": 2.0,
        })

    response = client.post("/api/research/session-tool-challengers", json={
        "observations": observations,
        "min_sample": 100,
        "min_folds": 3,
        "min_improvement_bps": 0.25,
    })

    assert response.status_code == 200
    body = response.json()
    assert body["multiple_testing_test_count"] == 1
    assert body["multiple_testing"].startswith("HOLM_BONFERRONI_ACROSS_ALL_OBSERVED")
    assert body["operational_switch_authorized"] is False
    assert body["automatic_model_update"] is False
    candidate = body["contexts"][0]["challengers"][0]
    assert candidate["matched_oos_cases"] == 120
    assert candidate["shadow_review_eligible"] is True
