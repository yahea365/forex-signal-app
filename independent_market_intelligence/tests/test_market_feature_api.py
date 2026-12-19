from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
import app.main as main


def _snapshot(symbol="EURUSD", count=120):
    start = datetime(2026, 1, 15, tzinfo=timezone.utc)
    candles = []
    close = 1.1
    for i in range(count):
        close += 0.0001 + (i % 3) * 0.00001
        op = close - 0.00002
        candles.append({
            "timestamp": (start + timedelta(hours=i)).isoformat(),
            "open": op, "high": close + 0.0001,
            "low": op - 0.0001, "close": close,
        })
    return {
        "snapshot_id": f"SNAP-{symbol}", "symbol": symbol, "timeframe": "H1",
        "source": "TEST_FIXTURE", "source_timestamp": candles[-1]["timestamp"],
        "candles": candles,
    }


def test_feature_timeline_api_reads_immutable_snapshot_and_preserves_gaps(monkeypatch):
    snapshot = _snapshot()
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: snapshot if sid == snapshot["snapshot_id"] else None)
    response = TestClient(app).post("/api/research/features/timeline", json={
        "snapshot_id": snapshot["snapshot_id"], "timestamp_semantics": "BAR_CLOSE",
    })
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["total_feature_count"] == 120
    assert body["returned_feature_count"] == 120
    assert body["timeline"][-1]["features"]["DXY_RETURN_Z"] is None
    assert body["timeline"][-1]["features"]["SPREAD_BPS"] is None
    assert body["policy"]["trade_execution"] == "DISABLED"


def test_feature_timeline_api_requires_provenance_for_spread_series(monkeypatch):
    snapshot = _snapshot()
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: snapshot if sid == snapshot["snapshot_id"] else None)
    response = TestClient(app).post("/api/research/features/timeline", json={
        "snapshot_id": snapshot["snapshot_id"], "timestamp_semantics": "BAR_CLOSE",
        "spread_by_timestamp": {snapshot["candles"][-1]["timestamp"]: 0.8},
    })
    assert response.status_code == 422
    assert "spread_source and spread_snapshot_id" in response.json()["detail"]


def test_feature_timeline_api_rejects_non_dxy_context_snapshot(monkeypatch):
    pair = _snapshot("EURUSD")
    other = _snapshot("GBPUSD")
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: pair if sid == pair["snapshot_id"] else other)
    response = TestClient(app).post("/api/research/features/timeline", json={
        "snapshot_id": pair["snapshot_id"], "timestamp_semantics": "BAR_CLOSE", "dxy_snapshot_id": "NOT-DXY",
    })
    assert response.status_code == 422


def test_feature_timeline_api_bounds_returned_rows(monkeypatch):
    snapshot = _snapshot(count=120)
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: snapshot if sid == snapshot["snapshot_id"] else None)
    response = TestClient(app).post("/api/research/features/timeline", json={
        "snapshot_id": snapshot["snapshot_id"], "timestamp_semantics": "BAR_CLOSE", "limit": 10,
    })
    assert response.status_code == 200
    assert response.json()["total_feature_count"] == 120
    assert response.json()["returned_feature_count"] == 10
    assert len(response.json()["timeline"]) == 10


def test_feature_timeline_api_requires_explicit_timestamp_semantics(monkeypatch):
    snapshot = _snapshot()
    monkeypatch.setattr(main.SNAPSHOTS, "get", lambda sid: snapshot if sid == snapshot["snapshot_id"] else None)
    response = TestClient(app).post("/api/research/features/timeline", json={
        "snapshot_id": snapshot["snapshot_id"],
    })
    assert response.status_code == 422
    assert "timestamp_semantics" in response.json()["detail"]
