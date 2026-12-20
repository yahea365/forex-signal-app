import pytest

from app.research.context_registry import ContextEvidenceRegistry, ContextEvidenceConflict
from app.research.context_evidence import canonical_sha256


def receipt():
    core = {
        "contract_version": "imi-context-evidence-v1",
        "kind": "NEWS",
        "provider_id": "vendor",
        "dataset_id": "dataset-a",
        "source_license_ref": "licence-a",
        "observed_at": "2026-12-20T12:00:00+00:00",
        "item_count": 1,
        "payload_sha256": "a" * 64,
        "validated": True,
        "interpretation": "PROVIDER_DATA_ONLY_NOT_A_FORECAST_OR_SIGNAL",
        "promotion": "FORBIDDEN",
    }
    core["evidence_sha256"] = canonical_sha256({
        "contract_version": core["contract_version"],
        "kind": core["kind"],
        "provider_id": core["provider_id"],
        "dataset_id": core["dataset_id"],
        "source_license_ref": core["source_license_ref"],
        "observed_at": core["observed_at"],
        "payload_sha256": core["payload_sha256"],
    })
    return core


def test_context_receipt_append_replay_and_verified_read(tmp_path):
    store = ContextEvidenceRegistry(str(tmp_path / "context.sqlite3"))
    item = receipt()
    assert store.append(item)["storage"] == "APPENDED"
    assert store.append(item)["storage"] == "IDEMPOTENT_REPLAY"
    assert store.get(item["evidence_sha256"]) == item
    assert len(store.list()) == 1


def test_same_digest_with_changed_receipt_conflicts(tmp_path):
    store = ContextEvidenceRegistry(str(tmp_path / "context.sqlite3"))
    item = receipt()
    store.append(item)
    altered = {**item, "dataset_id": "different"}
    with pytest.raises(ContextEvidenceConflict):
        store.append(altered)


def test_read_detects_database_receipt_tampering(tmp_path):
    store = ContextEvidenceRegistry(str(tmp_path / "context.sqlite3"))
    item = receipt()
    store.append(item)
    import sqlite3
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE context_receipts SET receipt_json=? WHERE evidence_sha256=?",
                   ('{"kind":"NEWS"}', item["evidence_sha256"]))
    with pytest.raises(KeyError):
        store.get(item["evidence_sha256"])
