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
    result = registry.append(snapshot(), receipt(private), {"trusted-auditor-key-1": public})
    assert result["status"] == INDEPENDENT_STATUS
    assert result["evidence_content_status"] == "NOT_FETCHED_OR_VERIFIED"
    assert result["license_legal_status"] == "NOT_A_LEGAL_OPINION"
    loaded = registry.get(result["attestation_id"], {"trusted-auditor-key-1": public})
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
    loaded = registry.get(item["attestation_id"], {"trusted-auditor-key-1": public})
    assert loaded["status"] == INDEPENDENT_STATUS
    assert loaded["status_at_record"] == PENDING_STATUS


def test_provenance_registry_rejects_invalid_signature_and_snapshot_mismatch(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "invalid.sqlite3"))
    bad = receipt(private)
    bad["license_reference"] = "different-license"
    with pytest.raises(ValueError, match="does not match the immutable snapshot"):
        registry.append(snapshot(), bad, {"trusted-auditor-key-1": public})

    bad = receipt(private)
    bad["signature"] = base64.b64encode(b"x" * 64).decode("ascii")
    with pytest.raises(ValueError, match="signature does not verify"):
        registry.append(snapshot(), bad, {"trusted-auditor-key-1": public})


def test_provenance_registry_does_not_call_provider_signature_independent(tmp_path):
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(tmp_path / "provider-signed.sqlite3"))
    result = registry.append(snapshot(), receipt(private, "PROVIDER"),
                             {"trusted-auditor-key-1": public})
    assert result["status"] == NONINDEPENDENT_STATUS


def test_provenance_registry_is_append_only_and_detects_payload_tampering(tmp_path):
    path = tmp_path / "append-only.sqlite3"
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(str(path))
    item = registry.append(snapshot(), receipt(private), {"trusted-auditor-key-1": public})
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
        registry.get(item["attestation_id"], {"trusted-auditor-key-1": public})


def test_provenance_registry_requires_https_evidence_and_trust_keys_are_strict():
    private, public = keypair()
    registry = ProvenanceAttestationRegistry(":memory:")
    bad = receipt(private)
    bad["evidence_uri"] = "http://evidence.example.org/license.pdf"
    with pytest.raises(ValueError, match="HTTPS"):
        registry.append(snapshot(), bad, {"trusted-auditor-key-1": public})
    with pytest.raises(ValueError, match="JSON object"):
        load_trusted_ed25519_keys("[]")
    with pytest.raises(ValueError, match="32 bytes"):
        load_trusted_ed25519_keys(json.dumps({"bad": base64.b64encode(b"x").decode()}))
