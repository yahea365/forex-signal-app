from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from app.main import app


def market_rows():
    start = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    rows = []
    price = 1.08
    for i in range(80):
        close = price * (1 + 0.0001 * i)
        open_ = price * (1 + 0.0001 * max(0, i - 1))
        rows.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": open_, "high": max(open_, close)*1.0002,
            "low": min(open_, close)*0.9998, "close": close,
        })
    return rows


def test_central_brain_api_is_shadow_only_and_returns_all_families():
    client = TestClient(app)
    response = client.post("/api/research/central-brain", json={
        "snapshots": {"EURUSD": market_rows()}, "max_candidates": 4
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["trading"] == "DISABLED"
    assert payload["adaptive_memory_context"]["mode"] == "ADAPTIVE_DIRECTIONAL_MEMORY_SHADOW_ONLY"
    assert payload["adaptive_memory_policy"].startswith("READ_ONLY_CONTEXT")
    assert payload["session_tool_audit_context"]["switch_authorized"] is False
    assert payload["tool_selection_policy"].startswith("READ_ONLY_RESEARCH_ADVISORY")
    assert len(payload["family_assessments"]) == 4
    assert payload["final_decision_engine"]["decision_count"] == 4
    assert payload["final_decision_engine"]["execution"] == "DISABLED"
    assert payload["final_decision_engine"]["delivery"] == "DISABLED"
    assert all(item["research_verdict"] == "RESEARCH_CANDIDATE"
               for item in payload["selected_research_candidates"])
    assert payload["candidate_budget"]["selected"] == len(payload["selected_research_candidates"])
    assert payload["candidate_supply_quality_monitor"]["passed_final_arbiter_before_budget"] >= len(payload["selected_research_candidates"])
    assert payload["promotion"] == "DISABLED"
    assert len(payload["specialist_reports"]["EURUSD"]) == 6
    assert payload["specialist_reports"]["EURUSD"][1]["status"] == "EVIDENCE_PENDING"


def test_central_brain_api_rejects_bad_symbol():
    client = TestClient(app)
    response = client.post("/api/research/central-brain", json={
        "snapshots": {"AUDUSD": market_rows()}
    })
    assert response.status_code == 422
