from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app


def stored_snapshot(snapshot_id="API-SNAP-1", symbol="EURUSD", with_spread=True):
    start = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
    candles = []
    for i in range(130):
        close = 1.10 + i * 0.0001
        candle = {
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close - 0.00005, "high": close + 0.0001,
            "low": close - 0.0001, "close": close,
        }
        if with_spread:
            candle["spread_bps"] = 1.2
        candles.append(candle)
    return {
        "snapshot_id": snapshot_id, "symbol": symbol, "timeframe": "M5",
        "source": "UNIT_TEST_FIXTURE", "source_timestamp": candles[-1]["timestamp"],
        "checksum_sha256": "b" * 64, "candles": candles,
    }


def test_snapshot_driven_api_uses_registry_data_and_ignores_caller_feature_claims(monkeypatch):
    from app.main import PERFORMANCE_MEMORY, SNAPSHOTS, TOOL_HYPOTHESES, RESEARCH_NEEDS

    observations = [{
        "family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
        "market_regime_at_issue": "TRENDING", "timeframe": "M5",
        "accepted": True, "outcome": "WIN", "net_return_bps": 2.0,
    } for _ in range(100)]
    observations += [{
        "family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
        "market_regime_at_issue": "TRENDING", "timeframe": "M5",
        "accepted": False, "outcome": "REJECTED_TP", "net_return_bps": 0.0,
    } for _ in range(6)]
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: observations)
    pair = stored_snapshot()
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: pair if snapshot_id == "API-SNAP-1" else None)
    monkeypatch.setattr(TOOL_HYPOTHESES, "add_many",
                        lambda proposals: {"received": len(proposals), "inserted": len(proposals)})
    monkeypatch.setattr(RESEARCH_NEEDS, "add_report",
                        lambda report: {"received": len(report["needs"]), "inserted": len(report["needs"])})

    client = TestClient(app)
    response = client.post("/api/research/autonomous-cycle/from-snapshot", json={
        "snapshot_id": "API-SNAP-1",
        "timestamp_semantics": "BAR_CLOSE",
        "available_features": ["DXY_RETURN_Z"],
    })
    assert response.status_code == 200
    body = response.json()
    evidence = body["market_feature_evidence"]
    assert evidence["snapshot_id"] == "API-SNAP-1"
    assert "SPREAD_BPS" in evidence["available_features"]
    assert "DXY_RETURN_Z" not in evidence["available_features"]
    assert body["caller_supplied_feature_list_used"] is False
    assert body["available_features_source"] == "DERIVED_FROM_CHECKSUM_VERIFIED_STORED_SNAPSHOT"
    assert body["evaluation"] == "NOT_RUN"
    assert body["trade_execution"] == "DISABLED"


def test_snapshot_driven_api_requires_explicit_timestamp_semantics(monkeypatch):
    from app.main import SNAPSHOTS
    pair = stored_snapshot()
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: pair)
    client = TestClient(app)
    response = client.post("/api/research/autonomous-cycle/from-snapshot",
                           json={"snapshot_id": "API-SNAP-1"})
    assert response.status_code == 422


def test_snapshot_driven_api_returns_404_for_unknown_snapshot(monkeypatch):
    from app.main import SNAPSHOTS
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: None)
    client = TestClient(app)
    response = client.post("/api/research/autonomous-cycle/from-snapshot",
                           json={"snapshot_id": "NOT-FOUND",
                                 "timestamp_semantics": "BAR_CLOSE"})
    assert response.status_code == 404


def test_snapshot_ingestion_triggers_cycle_only_with_explicit_timestamp_semantics(monkeypatch):
    from app.main import PERFORMANCE_MEMORY, SNAPSHOTS, TOOL_HYPOTHESES, RESEARCH_NEEDS

    pair = stored_snapshot("INGEST-SNAP")
    observations = [{
        "family": "SCALP", "symbol": "EURUSD", "session": "LONDON",
        "market_regime_at_issue": "TRENDING", "timeframe": "M5",
        "accepted": True, "outcome": "WIN", "net_return_bps": 2.0,
    } for _ in range(100)]
    monkeypatch.setattr(SNAPSHOTS, "save", lambda payload: {
        "snapshot_id": payload["snapshot_id"], "checksum_sha256": pair["checksum_sha256"],
        "status": "STORED",
    })
    monkeypatch.setattr(SNAPSHOTS, "get", lambda snapshot_id: pair if snapshot_id == "INGEST-SNAP" else None)
    monkeypatch.setattr(PERFORMANCE_MEMORY, "list", lambda limit: observations)
    monkeypatch.setattr(TOOL_HYPOTHESES, "add_many",
                        lambda proposals: {"received": len(proposals), "inserted": len(proposals)})
    monkeypatch.setattr(RESEARCH_NEEDS, "add_report",
                        lambda report: {"received": len(report["needs"]), "inserted": len(report["needs"])})

    client = TestClient(app)
    payload = {
        "snapshot_id": "INGEST-SNAP", "symbol": "EURUSD", "timeframe": "M5",
        "source": "fixture", "source_timestamp": pair["source_timestamp"],
        "candles": pair["candles"],
    }
    saved_only = client.post("/api/research/snapshots", json=payload)
    assert saved_only.status_code == 200
    assert saved_only.json()["research_cycle"]["status"] == "NOT_TRIGGERED"

    triggered = client.post("/api/research/snapshots",
                            json={**payload, "timestamp_semantics": "BAR_CLOSE"})
    assert triggered.status_code == 200
    assert triggered.json()["research_cycle"]["status"] == "TRIGGERED"
    assert triggered.json()["research_cycle"]["cycle"]["available_features_source"] == (
        "DERIVED_FROM_CHECKSUM_VERIFIED_STORED_SNAPSHOT"
    )


def test_dxy_snapshot_ingestion_is_auxiliary_and_does_not_start_pair_invention(monkeypatch):
    from app.main import SNAPSHOTS
    dxy = stored_snapshot("DXY-INGEST", "DXY")
    monkeypatch.setattr(SNAPSHOTS, "save", lambda payload: {
        "snapshot_id": payload["snapshot_id"], "checksum_sha256": dxy["checksum_sha256"],
        "status": "STORED",
    })
    client = TestClient(app)
    response = client.post("/api/research/snapshots", json={
        "snapshot_id": "DXY-INGEST", "symbol": "DXY", "timeframe": "M5",
        "source": "fixture", "source_timestamp": dxy["source_timestamp"],
        "candles": dxy["candles"], "timestamp_semantics": "BAR_CLOSE",
    })
    assert response.status_code == 200
    assert response.json()["research_cycle"]["status"] == "NOT_TRIGGERED"
    assert response.json()["research_cycle"]["reason"] == (
        "DXY_SNAPSHOT_IS_AUXILIARY_CONTEXT_NOT_A_TRADED_PAIR"
    )
