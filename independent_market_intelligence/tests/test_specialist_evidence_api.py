from fastapi.testclient import TestClient

import app.main as main
from app.main import app
from app.data.snapshot_registry import SnapshotRegistry
from app.research.specialist_evidence_registry import SpecialistEvidenceRegistry


def stored_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SNAPSHOTS", SnapshotRegistry(str(tmp_path / "snapshots.sqlite")))
    start = "2026-01-01T00:00:00+00:00"
    from datetime import datetime, timedelta
    start_dt = datetime.fromisoformat(start)
    candles = []
    for i in range(120):
        price = 1.1 + i * 0.00001
        candles.append({
            "timestamp": (start_dt + timedelta(minutes=i)).isoformat(),
            "open": price, "high": price + 0.0002,
            "low": price - 0.0002, "close": price + 0.00005,
        })
    payload = {
        "snapshot_id": "specialist-snapshot-1", "symbol": "EURUSD", "timeframe": "M5",
        "source": "trusted-feed",
        "source_timestamp": (start_dt + timedelta(minutes=121)).isoformat(),
        "source_license_ref": "license-v1", "provider_dataset_id": "EURUSD-M5-v1",
        "candles": candles,
    }
    receipt = main.SNAPSHOTS.save(payload)
    return main.SNAPSHOTS.get(receipt["snapshot_id"])


def request_body(snapshot):
    return {
        "snapshot_id": snapshot["snapshot_id"],
        "family": "SWING", "horizon": "SWING",
        "evidence_refs": [{
            "kind": "MARKET_SNAPSHOT",
            "reference": snapshot["snapshot_id"],
            "sha256": snapshot["checksum_sha256"],
        }],
    }


def specialist_output(manifest):
    return {
        "contract_version": "imi-specialist-evidence-v1",
        "specialist_id": "specialist-quant-01",
        "role": "QUANT_STATISTICIAN",
        "provider_id": "approved-ai-vendor",
        "model_id": "research-model", "model_version": "2026-12",
        "request_sha256": manifest["request_sha256"],
        "snapshot_id": manifest["snapshot_id"],
        "snapshot_sha256": manifest["snapshot_sha256"],
        "family": "SWING", "horizon": "SWING",
        "as_of": manifest["snapshot_timestamp"],
        "assessment": "ABSTAIN", "confidence": None,
        "calibration_status": "UNCALIBRATED", "calibration_ref": None,
        "evidence_refs": manifest["evidence_refs"],
        "findings": ["Independent calibration data is not connected."],
        "dissent": [], "assumptions": ["This response has no decision authority."],
        "abstain_reason": "No calibrated model evidence is available.",
        "latency_ms": 1200, "cost_usd": 0.02,
    }


def test_specialist_api_builds_manifest_and_stores_advisory_output(tmp_path, monkeypatch):
    snapshot = stored_snapshot(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "SPECIALIST_EVIDENCE",
        SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite")))
    monkeypatch.setenv("IMI_APPROVED_SPECIALIST_PROVIDERS", "approved-ai-vendor")
    client = TestClient(app)
    body = request_body(snapshot)
    manifest_response = client.post("/api/research/specialists/input-manifest", json=body)
    assert manifest_response.status_code == 200, manifest_response.text
    manifest = manifest_response.json()["manifest"]
    assert manifest_response.json()["external_provider_connected"] is False
    output = specialist_output(manifest)
    posted = client.post("/api/research/specialists/evidence",
                         json={**body, "output": output})
    assert posted.status_code == 200, posted.text
    item = posted.json()
    assert item["source_trust"] == "EXTERNAL_MODEL_OUTPUT_UNVERIFIED"
    assert item["decision_authority"] == "ADVISORY_EVIDENCE_NOT_A_VOTE"
    listed = client.get("/api/research/specialists/evidence",
                        params={"snapshot_id": snapshot["snapshot_id"], "family": "SWING"})
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1


def test_specialist_api_requires_operator_approved_provider(tmp_path, monkeypatch):
    snapshot = stored_snapshot(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "SPECIALIST_EVIDENCE",
        SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite")))
    monkeypatch.delenv("IMI_APPROVED_SPECIALIST_PROVIDERS", raising=False)
    client = TestClient(app)
    body = request_body(snapshot)
    manifest = client.post("/api/research/specialists/input-manifest", json=body).json()["manifest"]
    response = client.post("/api/research/specialists/evidence",
                           json={**body, "output": specialist_output(manifest)})
    assert response.status_code == 503


def test_specialist_api_rejects_output_not_bound_to_manifest(tmp_path, monkeypatch):
    snapshot = stored_snapshot(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "SPECIALIST_EVIDENCE",
        SpecialistEvidenceRegistry(str(tmp_path / "specialists.sqlite")))
    monkeypatch.setenv("IMI_APPROVED_SPECIALIST_PROVIDERS", "approved-ai-vendor")
    client = TestClient(app)
    body = request_body(snapshot)
    manifest = client.post("/api/research/specialists/input-manifest", json=body).json()["manifest"]
    output = specialist_output(manifest)
    output["request_sha256"] = "f" * 64
    response = client.post("/api/research/specialists/evidence",
                           json={**body, "output": output})
    assert response.status_code == 422


def test_specialist_panel_endpoint_calls_gateway_and_persists_advisory_evidence(tmp_path, monkeypatch):
    from types import SimpleNamespace
    snapshot = stored_snapshot(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "SPECIALIST_EVIDENCE",
        SpecialistEvidenceRegistry(str(tmp_path / "panel-specialists.sqlite")))
    class FakeRouteConfig:
        @staticmethod
        def route_for(role, family=None):
            return SimpleNamespace(
                provider_id="approved-ai-vendor",
                model_id="research-model",
                model_version="2026-12",
            )
    class FakeGatewayConfig:
        @staticmethod
        def from_env():
            return FakeRouteConfig()
    monkeypatch.setattr(main, "SpecialistGatewayConfig", FakeGatewayConfig)

    def fake_request(role, manifest, config):
        item = specialist_output(manifest)
        item["role"] = role
        item["specialist_id"] = "specialist-" + role.lower()
        item["assessment"] = "CONTRADICT"
        item["abstain_reason"] = None
        item["findings"] = ["Independent model dissent for chief review."]
        item["dissent"] = ["The candidate lacks sufficient pre-release evidence."]
        return item

    monkeypatch.setattr(main, "request_specialist_review", fake_request)
    client = TestClient(app)
    body = request_body(snapshot)
    response = client.post(
        "/api/research/specialists/panel/" + snapshot["snapshot_id"],
        json={**body, "roles": ["NEWS"]},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["panel_status"] == "COMPLETED"
    assert result["completed"] == 1
    assert result["items"][0]["decision_authority"] == "ADVISORY_EVIDENCE_NOT_A_VOTE"
