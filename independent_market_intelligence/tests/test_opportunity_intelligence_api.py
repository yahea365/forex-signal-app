from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


def test_discovery_and_invention_api_uses_registered_snapshot_only(monkeypatch, tmp_path):
    import app.main as main
    monkeypatch.setattr(main, "inventor_status", lambda: {"inventor_enabled": True, "reason": "TEST_NON_HOLIDAY", "local_date": "2026-12-23", "timezone": "Europe/Berlin"})
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.invention_registry import InventionRegistry

    snapshots = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    inventions = InventionRegistry(str(tmp_path / "inventions.sqlite3"))
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for i in range(150):
        price = 1.1 + i * 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": price, "high": price + 0.0001,
            "low": price - 0.0001, "close": price + 0.00002,
        })
    payload = {
        "snapshot_id": "intelligence-api-snapshot",
        "symbol": "EURUSD", "timeframe": "M5",
        "source": "approved-test-provider",
        "source_timestamp": candles[-1]["timestamp"],
        "source_license_ref": "test-license",
        "provider_dataset_id": "test-dataset",
        "candles": candles,
    }
    snapshots.save(payload)
    monkeypatch.setattr(main, "SNAPSHOTS", snapshots)
    monkeypatch.setattr(main, "INVENTIONS", inventions)

    client = TestClient(main.app)
    response = client.post(
        "/api/research/intelligence/discover/intelligence-api-snapshot?family=SCALP&limit=3"
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["discovery"]["mode"] == "MARKET_OPPORTUNITY_DISCOVERY"
    assert result["inventor"]["generated"] == 3
    assert result["evaluator"]["status"] == "AWAITING_PREREGISTERED_OOS_EVIDENCE"
    assert result["chief_decision"]["signal_emission"] == "DISABLED"
    assert len(inventions.list("SCALP")) == 3


def test_discovery_api_returns_404_for_unknown_snapshot():
    from app.main import app
    client = TestClient(app)
    response = client.post("/api/research/intelligence/discover/not-found?family=SCALP")
    assert response.status_code == 404
