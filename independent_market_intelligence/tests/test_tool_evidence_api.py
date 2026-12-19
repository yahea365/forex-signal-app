from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from app.main import app


def test_tool_evidence_api_computes_tqi_from_oos_rows():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(120):
        issued = start + timedelta(minutes=2 * i)
        outcome = i % 2
        rows.append({
            "event_id": f"api-event-{i}",
            "is_oos": True,
            "issued_at": issued.isoformat(),
            "resolved_at": (issued + timedelta(minutes=1)).isoformat(),
            "fold_id": f"fold-{i // 40 + 1}",
            "outcome": outcome,
            "candidate_probability": 0.9 if outcome else 0.1,
            "baseline_probability": 0.5,
            "candidate_active": True,
            "baseline_active": True,
            "candidate_gross_return_bps": 5.0,
            "baseline_gross_return_bps": 2.0,
            "spread_bps": 0.2,
            "commission_bps": 0.1,
            "slippage_bps": 0.1,
            "swap_bps": 0.1,
        })
    response = TestClient(app).post("/api/research/tool-evidence/evaluate", json={
        "candidate_id": "api-candidate",
        "incumbent_id": "api-incumbent",
        "preregistration_id": "API-PR-1",
        "data_snapshot_id": "API-SNAP-1",
        "observations": rows,
    })
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["evidence_source"] == "COMPUTED_FROM_FROZEN_CHRONOLOGICAL_OOS_OBSERVATIONS"
    assert body["metrics"]["candidate_net_expectancy_bps"] == 4.5
    assert body["metrics"]["baseline_net_expectancy_bps"] == 1.5
    assert body["policy"]["trade_execution"] == "DISABLED"


def test_tool_evidence_api_rejects_missing_cost_fields():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(100):
        issued = start + timedelta(minutes=2 * i)
        row = {
            "event_id": f"api-missing-{i}",
            "is_oos": True,
            "issued_at": issued.isoformat(),
            "resolved_at": (issued + timedelta(minutes=1)).isoformat(),
            "fold_id": f"fold-{i // 50 + 1}",
            "outcome": i % 2,
            "candidate_probability": 0.8 if i % 2 else 0.2,
            "baseline_probability": 0.5,
            "candidate_active": True,
            "baseline_active": True,
            "candidate_gross_return_bps": 4.0,
            "baseline_gross_return_bps": 2.0,
            "spread_bps": 0.2,
            "commission_bps": 0.1,
            "slippage_bps": 0.1,
            "swap_bps": 0.1,
        }
        rows.append(row)
    del rows[0]["swap_bps"]
    response = TestClient(app).post("/api/research/tool-evidence/evaluate", json={
        "candidate_id": "api-candidate",
        "incumbent_id": "api-incumbent",
        "preregistration_id": "API-PR-2",
        "data_snapshot_id": "API-SNAP-2",
        "observations": rows,
    })
    assert response.status_code == 422
