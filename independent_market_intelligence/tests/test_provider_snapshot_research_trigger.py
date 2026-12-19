from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app


def market_snapshot():
    start = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
    candles = []
    for i in range(130):
        close = 1.10 + i * 0.0001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close - 0.00005, "high": close + 0.0001,
            "low": close - 0.0001, "close": close,
        })
    return SimpleNamespace(
        snapshot_id="PROVIDER-SNAPSHOT-1", symbol="EURUSD", timeframe="M5",
        source="TWELVEDATA_FX", source_timestamp=candles[-1]["timestamp"],
        candles=tuple(candles),
    )


def test_provider_ingestion_triggers_research_only_with_explicit_candle_semantics(monkeypatch):
    from app.main import (TWELVE_DATA, SNAPSHOTS, PERFORMANCE_MEMORY,
                          RESEARCH_NEEDS, TOOL_HYPOTHESES)
    snapshot = market_snapshot()
    stored = {
        "snapshot_id": snapshot.snapshot_id, "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe, "source": snapshot.source,
        "source_timestamp": snapshot.source_timestamp,
        "checksum_sha256": "e" * 64, "candles": list(snapshot.candles),
    }
    monkeypatch.setattr(TWELVE_DATA, "latest", lambda symbol, timeframe, outputsize: snapshot)
    monkeypatch.setattr(TWELVE_DATA, "PROVIDER_ID", "TWELVEDATA_FX")
    monkeypatch.setattr(SNAPSHOTS, "save", lambda payload: {
        "snapshot_id": payload["snapshot_id"], "checksum_sha256": stored["checksum_sha256"],
        "status": "STORED",
    })
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: stored if snapshot_id == stored["snapshot_id"] else None)
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: [])
    monkeypatch.setattr(RESEARCH_NEEDS, "list", lambda limit: [])
    monkeypatch.setattr(RESEARCH_NEEDS, "add_report", lambda report: {
        "received": len(report["needs"]), "inserted": len(report["needs"])})
    monkeypatch.setattr(TOOL_HYPOTHESES, "add_many", lambda proposals: {
        "received": len(proposals), "inserted": len(proposals)})

    client = TestClient(app)
    passive = client.get("/api/data/market-snapshot/EURUSD/M5")
    assert passive.status_code == 200
    assert passive.json()["research_cycle"]["status"] == "NOT_TRIGGERED"

    triggered = client.get("/api/data/market-snapshot/EURUSD/M5",
                           params={"timestamp_semantics": "BAR_CLOSE"})
    assert triggered.status_code == 200
    body = triggered.json()
    assert body["research_cycle"]["status"] == "TRIGGERED"
    assert body["research_cycle"]["cycle"]["market_feature_evidence"]["snapshot_id"] == (
        "PROVIDER-SNAPSHOT-1"
    )
    assert body["research_cycle"]["cycle"]["available_features_source"] == (
        "DERIVED_FROM_CHECKSUM_VERIFIED_STORED_SNAPSHOT"
    )
    assert body["research_cycle"]["cycle"]["evaluation"] == "NOT_RUN"
    assert body["research_cycle"]["cycle"]["trade_execution"] == "DISABLED"


def test_provider_ingestion_rejects_mismatched_dxy_auxiliary_snapshot(monkeypatch):
    from app.main import TWELVE_DATA, SNAPSHOTS
    snapshot = market_snapshot()
    pair = {
        "snapshot_id": snapshot.snapshot_id, "symbol": snapshot.symbol,
        "timeframe": snapshot.timeframe, "source": snapshot.source,
        "source_timestamp": snapshot.source_timestamp,
        "checksum_sha256": "e" * 64, "candles": list(snapshot.candles),
    }
    dxy = {"snapshot_id": "DXY-H1", "symbol": "DXY", "timeframe": "H1"}
    monkeypatch.setattr(TWELVE_DATA, "latest", lambda symbol, timeframe, outputsize: snapshot)
    monkeypatch.setattr(SNAPSHOTS, "save", lambda payload: {"snapshot_id": snapshot.snapshot_id})
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: dxy if snapshot_id == "DXY-H1" else pair)
    client = TestClient(app)
    response = client.get("/api/data/market-snapshot/EURUSD/M5",
                          params={"timestamp_semantics": "BAR_CLOSE",
                                  "dxy_snapshot_id": "DXY-H1"})
    assert response.status_code == 422
