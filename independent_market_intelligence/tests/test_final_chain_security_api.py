from fastapi.testclient import TestClient

import app.main as main


def test_final_chain_evaluation_requires_bearer_token(monkeypatch):
    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setattr(main, "API_TOKEN", "test-only-secret-0123456789abcdef0123456789")

    payload = {
        "invention_id": "a" * 64,
        "preregistration_id": "prereg-unknown",
        "snapshot_id": "snapshot-unknown",
        "sandbox_run_id": "b" * 64,
    }

    client = TestClient(main.app)
    missing = client.post("/api/research/final-chain/evaluate", json=payload)
    assert missing.status_code == 401
    assert missing.json()["detail"] == "Unauthorized"

    wrong = client.post(
        "/api/research/final-chain/evaluate",
        json=payload,
        headers={"Authorization": "Bearer incorrect"},
    )
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "Unauthorized"

    authorized = client.post(
        "/api/research/final-chain/evaluate",
        json=payload,
        headers={"Authorization": "Bearer test-only-secret-0123456789abcdef0123456789"},
    )
    # Authentication passed; the deliberately unknown first reference is now
    # rejected by the server-side registry rather than by the auth layer.
    assert authorized.status_code == 404
    assert "invention_id reference not found" in authorized.json()["detail"]
