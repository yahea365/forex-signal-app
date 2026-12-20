from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.data.provenance_attestation_registry import (
    CONTRACT_VERSION,
    INDEPENDENT_STATUS,
    NONINDEPENDENT_STATUS,
    PENDING_STATUS,
    ProvenanceAttestationRegistry,
    canonical_json,
    load_trusted_ed25519_keys,
)


def snapshot():
    return {
        "snapshot_id": "snapshot-prov-001",
        "checksum_sha256": "a" * 64,
        "source": "provider-001",
        "provider_dataset_id": "dataset-001",
        "source_license_ref": "license-001",
        "source_timestamp": "2026-01-02T00:00:00+00:00",
    }


def keypair():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private, base64.b64encode(public).decode("ascii")


def trusted_keys(public, issuer_id="auditor-001", issuer_role="INDEPENDENT_AUDITOR"):
    return {"trusted-auditor-key-1": {
        "public_key": public, "issuer_id": issuer_id, "issuer_role": issuer_role,
    }}


def receipt(private, issuer_role="INDEPENDENT_AUDITOR"):
    value = {
        "contract_version": CONTRACT_VERSION,
        "attestation_scope": "SNAPSHOT_SOURCE_AND_LICENSE_REFERENCE",
        "snapshot_id": "snapshot-prov-001",
        "snapshot_checksum_sha256": "a" * 64,
        "provider_id": "provider-001",
        "dataset_id": "dataset-001",
        "license_reference": "license-001",
        "source_timestamp": "2026-01-02T00:00:00+00:00",
        "evidence_uri": "https://evidence.example.org/license/001.pdf",
        "evidence_sha256": hashlib.sha256(b"license evidence placeholder").hexdigest(),
        "issuer_id": "auditor-001" if issuer_role == "INDEPENDENT_AUDITOR" else "provider-001",
        "issuer_role": issuer_role,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "key_id": "trusted-auditor-key-1",
    }
    value["signature"] = base64.b64encode(
        private.sign(canonical_json(value).encode("utf-8"))
    ).decode("ascii")
    return value


def test_provenance_registry_verifies_trusted_independent_ed25519_attestation(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "provenance.sqlite3"))
    result = registry.append(snapshot(), receipt(private), trusted_keys(public))
    assert result["status"] == INDEPENDENT_STATUS
    assert result["evidence_content_status"] == "NOT_FETCHED_OR_VERIFIED"
    assert result["license_legal_status"] == "NOT_A_LEGAL_OPINION"
    loaded = registry.get(result["attestation_id"], trusted_keys(public))
    assert loaded["receipt"]["issuer_role"] == "INDEPENDENT_AUDITOR"
    assert loaded["trust_key_sha256"] == hashlib.sha256(
        base64.b64decode(public)
    ).hexdigest()


def test_provenance_registry_keeps_unanchored_claim_pending_then_resolves_trust(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "pending.sqlite3"))
    item = registry.append(snapshot(), receipt(private), {})
    assert item["status"] == PENDING_STATUS
    assert item["status_at_record"] == PENDING_STATUS
    loaded = registry.get(item["attestation_id"], trusted_keys(public))
    assert loaded["status"] == INDEPENDENT_STATUS
    assert loaded["status_at_record"] == PENDING_STATUS


def test_provenance_registry_rejects_invalid_signature_and_snapshot_mismatch(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "invalid.sqlite3"))
    bad = receipt(private)
    bad["license_reference"] = "different-license"
    with pytest.raises(ValueError, match="does not match the immutable snapshot"):
        registry.append(snapshot(), bad, trusted_keys(public))

    bad = receipt(private)
    bad["signature"] = base64.b64encode(b"x" * 64).decode("ascii")
    with pytest.raises(ValueError, match="signature does not verify"):
        registry.append(snapshot(), bad, trusted_keys(public))


def test_provenance_registry_does_not_call_provider_signature_independent(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "provider-signed.sqlite3"))
    result = registry.append(snapshot(), receipt(private, "PROVIDER"),
                             trusted_keys(public, "provider-001", "PROVIDER"))
    assert result["status"] == NONINDEPENDENT_STATUS


def test_provenance_registry_is_append_only_and_detects_payload_tampering(tmp_path):
    path = tmp_path / "append-only.sqlite3"
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(path))
    item = registry.append(snapshot(), receipt(private), trusted_keys(public))
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE source_license_attestations SET issuer_id='changed' WHERE attestation_id=?",
                       (item["attestation_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM source_license_attestations WHERE attestation_id=?",
                       (item["attestation_id"],))
        db.execute("DROP TRIGGER source_license_attestations_no_update")
        row = db.execute("SELECT receipt_json FROM source_license_attestations WHERE attestation_id=?",
                         (item["attestation_id"],)).fetchone()
        payload = json.loads(row[0])
        payload["license_reference"] = "tampered"
        db.execute("UPDATE source_license_attestations SET receipt_json=? WHERE attestation_id=?",
                   (json.dumps(payload, sort_keys=True, separators=(",", ":")),
                    item["attestation_id"]))
    with pytest.raises(RuntimeError, match="integrity verification failed"):
        registry.get(item["attestation_id"], trusted_keys(public))


def test_provenance_registry_requires_https_evidence_and_trust_keys_are_strict():
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(":memory:")
    bad = receipt(private)
    bad["evidence_uri"] = "http://evidence.example.org/license.pdf"
    with pytest.raises(ValueError, match="HTTPS"):
        registry.append(snapshot(), bad, trusted_keys(public))
    with pytest.raises(ValueError, match="JSON object"):
        load_trusted_ed25519_keys("[]")
    with pytest.raises(ValueError, match="32 bytes"):
        load_trusted_ed25519_keys(json.dumps({"bad": {"public_key": base64.b64encode(b"x").decode(),
                                  "issuer_id": "auditor-001",
                                  "issuer_role": "INDEPENDENT_AUDITOR"}}))


def test_provenance_attestation_api_resolves_snapshot_and_signed_receipt(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.evidence_content_registry import EvidenceContentVerificationRegistry

    private, public = keypair()
    snapshots = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    candles = []
    price = 1.1
    for index in range(120):
        close = price * 1.0001
        candles.append({
            "timestamp": f"2026-01-01T{index // 12:02d}:{(index % 12) * 5:02d}:00+00:00",
            "open": price, "high": close * 1.0001,
            "low": price * 0.9999, "close": close,
        })
        price = close
    snapshot_payload = {
        "snapshot_id": "api-snapshot-001", "symbol": "EURUSD", "timeframe": "M5",
        "source": "provider-api-001", "source_timestamp": "2026-01-02T00:00:00+00:00",
        "source_license_ref": "license-api-001", "provider_dataset_id": "dataset-api-001",
        "candles": candles,
    }
    saved = snapshots.save(snapshot_payload)
    stored = snapshots.get(saved["snapshot_id"])
    registry = ProvenanceAttestationRegistry(str(tmp_path / "api-provenance.sqlite3"))
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SNAPSHOTS", snapshots)
    monkeypatch.setattr(main, "PROVENANCE_ATTESTATIONS", registry)
    monkeypatch.setattr(main, "EVIDENCE_CONTENT_VERIFICATIONS",
                        EvidenceContentVerificationRegistry(str(tmp_path / "evidence-content.sqlite3")))
    monkeypatch.setattr(main, "PROVENANCE_TRUSTED_KEYS",
                        {"trusted-auditor-key-1": {
                            "public_key": public, "issuer_id": "auditor-api-001",
                            "issuer_role": "INDEPENDENT_AUDITOR",
                        }})
    claim = {
        "contract_version": CONTRACT_VERSION,
        "attestation_scope": "SNAPSHOT_SOURCE_AND_LICENSE_REFERENCE",
        "snapshot_id": stored["snapshot_id"],
        "snapshot_checksum_sha256": stored["checksum_sha256"],
        "provider_id": stored["source"],
        "dataset_id": stored["provider_dataset_id"],
        "license_reference": stored["source_license_ref"],
        "source_timestamp": stored["source_timestamp"],
        "evidence_uri": "https://evidence.example.org/api-license.pdf",
        "evidence_sha256": hashlib.sha256(b"api license document").hexdigest(),
        "issuer_id": "auditor-api-001",
        "issuer_role": "INDEPENDENT_AUDITOR",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "key_id": "trusted-auditor-key-1",
    }
    claim["signature"] = base64.b64encode(
        private.sign(canonical_json(claim).encode("utf-8"))
    ).decode("ascii")
    client = TestClient(main.app)
    response = client.post("/api/research/provenance/attestations", json={
        "snapshot_id": stored["snapshot_id"], "receipt": claim,
    })
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["status"] == INDEPENDENT_STATUS
    upload = client.post("/api/research/evidence-content/verify", json={
        "attestation_type": "PROVENANCE_ATTESTATION",
        "attestation_id": created["attestation_id"],
        "evidence_role": "SOURCE_LICENSE_DOCUMENT",
        "content_base64": base64.b64encode(b"api license document").decode("ascii"),
    })
    assert upload.status_code == 200, upload.text
    assert upload.json()["status"] == "HASH_MATCHED_TO_SIGNED_CLAIM"
    fetched = client.get("/api/research/provenance/attestations/" + created["attestation_id"])
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["attestation_id"] == created["attestation_id"]
    assert fetched.json()["evidence_content_status"] == "HASH_MATCHED_TO_SIGNED_CLAIM"
    listed = client.get("/api/research/snapshots/" + stored["snapshot_id"] + "/provenance-attestations")
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["items"]) == 1


def test_provenance_registry_rejects_key_used_by_different_attestor_identity(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "identity-mismatch.sqlite3"))
    with pytest.raises(ValueError, match="identity or role"):
        registry.append(
            snapshot(), receipt(private),
            trusted_keys(public, issuer_id="someone-else", issuer_role="INDEPENDENT_AUDITOR"),
        )
