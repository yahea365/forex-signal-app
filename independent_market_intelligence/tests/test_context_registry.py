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
        db.execute("DROP TRIGGER context_receipts_no_update")
        db.execute("UPDATE context_receipts SET receipt_json=? WHERE evidence_sha256=?",
                   ('{"kind":"NEWS"}', item["evidence_sha256"]))
    with pytest.raises(RuntimeError, match="malformed|checksum"):
        store.get(item["evidence_sha256"])


def test_context_ledger_rejects_forged_digest_and_is_append_only(tmp_path):
    import sqlite3
    store = ContextEvidenceRegistry(str(tmp_path / "immutable-context.sqlite3"))
    item = receipt()
    forged = {**item, "dataset_id": "forged-dataset"}
    with pytest.raises(ValueError, match="does not match"):
        store.append(forged)
    store.append(item)
    with sqlite3.connect(store.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE context_receipts SET kind='MACRO' WHERE evidence_sha256=?",
                       (item["evidence_sha256"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM context_receipts WHERE evidence_sha256=?",
                       (item["evidence_sha256"],))


def test_context_ledger_list_verifies_each_receipt(tmp_path):
    import sqlite3
    store = ContextEvidenceRegistry(str(tmp_path / "list-context.sqlite3"))
    item = receipt()
    store.append(item)
    with sqlite3.connect(store.path) as db:
        db.execute("DROP TRIGGER context_receipts_no_update")
        db.execute("UPDATE context_receipts SET receipt_json=? WHERE evidence_sha256=?",
                   ('{"kind":"NEWS"}', item["evidence_sha256"]))
    with pytest.raises(RuntimeError):
        store.list()
