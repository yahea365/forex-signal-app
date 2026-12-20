from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient


def _snapshot():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index in range(80):
        close = 1.0 + index * 0.001
        opening = 1.0 + max(0, index - 1) * 0.001
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": opening,
            "high": max(opening, close) * 1.001,
            "low": min(opening, close) * 0.999,
            "close": close,
        })
    return {
        "snapshot_id": "stored-wave-snapshot",
        "symbol": "EURUSD",
        "timeframe": "M5",
        "source": "test-provider",
        "source_timestamp": candles[-1]["timestamp"],
        "candles": candles,
    }


def test_wave_anatomy_api_uses_only_stored_snapshot(monkeypatch):
    import app.main as main

    class Store:
        def get(self, snapshot_id):
            return _snapshot() if snapshot_id == "stored-wave-snapshot" else None

    monkeypatch.setattr(main, "SNAPSHOTS", Store())
    client = TestClient(main.app)
    response = client.post("/api/research/snapshots/stored-wave-snapshot/wave-anatomy")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["snapshot_id"] == "stored-wave-snapshot"
    assert result["research_only"] is True
    assert result["signal_emission"] == "DISABLED"
    assert result["epistemic_status"]["future_data_used"] is False


def test_wave_anatomy_api_returns_404_for_unknown_snapshot(monkeypatch):
    import app.main as main

    class Store:
        def get(self, snapshot_id):
            return None

    monkeypatch.setattr(main, "SNAPSHOTS", Store())
    response = TestClient(main.app).post(
        "/api/research/snapshots/missing/wave-anatomy"
    )
    assert response.status_code == 404


def test_wave_anatomy_api_fails_closed_on_corrupt_snapshot(monkeypatch):
    import app.main as main

    class Store:
        def get(self, snapshot_id):
            raise RuntimeError("checksum mismatch")

    monkeypatch.setattr(main, "SNAPSHOTS", Store())
    response = TestClient(main.app).post(
        "/api/research/snapshots/corrupt/wave-anatomy"
    )
    assert response.status_code == 500
    assert "integrity check failed" in response.json()["detail"]
