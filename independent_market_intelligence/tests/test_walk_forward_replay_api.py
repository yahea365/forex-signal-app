from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.research.tool_invention import invent_tool_candidates


def _replay_request():
    specs = invent_tool_candidates(
        "SCALP", "LONDON", "TRENDING",
        ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
         "EMA_ALIGNMENT", "ATR_PCT", "WICK_REJECTION", "RSI", "DXY_RETURN_Z"],
    )
    candidate = next(x for x in specs if x["tool_name"] == "SESSION_NORMALIZED_MOMENTUM")
    incumbent = next(x for x in specs if x["tool_name"] == "TREND_PULLBACK_CONFIRMATION")
    incumbent["buy_rules"], incumbent["sell_rules"] = incumbent["sell_rules"], incumbent["buy_rules"]
    incumbent["tool_id"] = "IMI-API-INCUMBENT-INVERTED"
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(120):
        issued = start + timedelta(minutes=2 * i)
        rows.append({
            "event_id": f"api-replay-{i}",
            "is_oos": True,
            "issued_at": issued.isoformat(),
            "resolved_at": (issued + timedelta(minutes=1)).isoformat(),
            "fold_id": f"fold-{i // 40 + 1}",
            "features": {
                "MOMENTUM_Z": 2.0, "SESSION_VOLATILITY_PERCENTILE": 0.5,
                "SPREAD_BPS": 0.5, "EMA_ALIGNMENT": 1.0, "ATR_PCT": 0.001,
                "WICK_REJECTION": 0.1, "RSI": 60.0, "DXY_RETURN_Z": -0.2,
            },
            "realized_return_bps": 5.0,
            "spread_bps": 0.2, "commission_bps": 0.1,
            "slippage_bps": 0.1, "swap_bps": 0.1,
        })
    return {
        "candidate_spec": candidate,
        "incumbent_spec": incumbent,
        "preregistration_id": "PR-API-REPLAY",
        "data_snapshot_id": "SNAP-API-REPLAY",
        "observations": rows,
    }


def test_walk_forward_replay_api_returns_tqi_and_audit_trace():
    response = TestClient(app).post("/api/research/tool-replay/walk-forward", json=_replay_request())
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["evidence_source"] == "PREQUENTIAL_WALK_FORWARD_REPLAY_OF_FROZEN_DSL_SPECS"
    assert body["metrics"]["oos_sample_size"] == 120
    assert body["replay"]["prequential_probability_examples"][1]["candidate_probability_up"] > 0.5
    assert body["policy"]["trade_execution"] == "DISABLED"


def test_walk_forward_replay_api_rejects_non_oos_rows():
    payload = _replay_request()
    payload["observations"][0]["is_oos"] = False
    response = TestClient(app).post("/api/research/tool-replay/walk-forward", json=payload)
    assert response.status_code == 422
