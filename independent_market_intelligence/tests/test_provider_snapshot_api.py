from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient


def provider_snapshot():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for i in range(120):
        price = 1.1 + i * 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": price, "high": price + 0.0001,
            "low": price - 0.0001, "close": price + 0.00002,
        })
    return {
        "snapshot_id": "provider-test-snapshot",
        "symbol": "EURUSD", "timeframe": "M5",
        "source": "trusted-feed",
        "source_timestamp": (start + timedelta(minutes=5*120)).isoformat(),
        "source_license_ref": "license-v1",
        "provider_dataset_id": "dataset-v1",
        "candles": candles,
    }


def test_provider_snapshot_api_fetches_and_persists_only_allowlisted_source(monkeypatch, tmp_path):
    import app.main as main
    from app.data.snapshot_registry import SnapshotRegistry
    monkeypatch.setattr(main, "SNAPSHOTS",
        SnapshotRegistry(str(tmp_path / "snapshots.sqlite")))
    monkeypatch.setattr(main, "fetch_provider_snapshot",
        lambda symbol, timeframe: provider_snapshot())
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "trusted-feed")
    client = TestClient(main.app)
    response = client.post("/api/data/provider/snapshot",
                           json={"symbol": "EURUSD", "timeframe": "M5"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["data_origin"] == "CONFIGURED_EXTERNAL_PROVIDER"
    assert result["synthetic_data"] == "NOT_USED"
    assert result["promotion"] == "FORBIDDEN"
    stored = main.SNAPSHOTS.get("provider-test-snapshot")
    assert stored["source_license_ref"] == "license-v1"
    assert len(stored["candles"]) == 120


def test_provider_snapshot_api_blocks_unapproved_provider(monkeypatch, tmp_path):
    import app.main as main
    from app.data.snapshot_registry import SnapshotRegistry
    monkeypatch.setattr(main, "SNAPSHOTS",
        SnapshotRegistry(str(tmp_path / "snapshots.sqlite")))
    monkeypatch.setattr(main, "fetch_provider_snapshot",
        lambda symbol, timeframe: provider_snapshot())
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "other-feed")
    client = TestClient(main.app)
    response = client.post("/api/data/provider/snapshot",
                           json={"symbol": "EURUSD", "timeframe": "M5"})
    assert response.status_code == 403
    assert main.SNAPSHOTS.get("provider-test-snapshot") is None


def test_provider_snapshot_api_returns_503_when_provider_unconfigured(monkeypatch):
    import app.main as main
    from app.data.provider_client import ProviderNotConfigured
    monkeypatch.setattr(main, "fetch_provider_snapshot",
        lambda symbol, timeframe: (_ for _ in ()).throw(
            ProviderNotConfigured("provider configuration missing")))
    client = TestClient(main.app)
    response = client.post("/api/data/provider/snapshot",
                           json={"symbol": "EURUSD", "timeframe": "M5"})
    assert response.status_code == 503
    assert "provider configuration missing" in response.text
