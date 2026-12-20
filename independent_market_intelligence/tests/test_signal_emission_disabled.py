from fastapi.testclient import TestClient


def test_signal_creation_and_lifecycle_mutation_are_disabled():
    import app.main as main
    client = TestClient(main.app)
    payload = {
        "family": "SCALP", "symbol": "EURUSD", "direction": "BUY",
        "reference_price": 1.1, "horizon": "M5",
        "data_status": "RESEARCH_ONLY", "rationale": "test only",
    }
    created = client.post("/api/signals", json=payload)
    assert created.status_code == 403
    assert "Signal emission is disabled" in created.json()["detail"]

    changed = client.patch("/api/signals/not-a-real-id/status",
                           params={"status": "ACTIVE"})
    assert changed.status_code == 403
    assert "lifecycle mutation is disabled" in changed.json()["detail"]
