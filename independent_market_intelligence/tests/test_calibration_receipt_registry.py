import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.research.calibration_receipt_registry import (
    CalibrationHoldoutReuseError, CalibrationReceiptError, CalibrationReceiptRegistry,
)


def observations(n=240):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for index in range(n):
        predicted = start + timedelta(days=index)
        rows.append({
            "candidate_id": f"cal-candidate-{index}",
            "predicted_probability": 0.8 if index % 4 in (0, 1, 2) else 0.2,
            "net_profitable": index % 4 in (0, 1),
            "prediction_generated_at": predicted.isoformat(),
            "outcome_observed_at": (predicted + timedelta(minutes=5)).isoformat(),
            "date_cluster": predicted.date().isoformat(),
        })
    return rows


def register(registry, **overrides):
    args = {
        "observations": observations(),
        "model_id": "imi.scalp.eurusd",
        "model_version": "v1",
        "family": "SCALP",
        "symbol": "EURUSD",
        "session": "LONDON",
        "holdout_id": "holdout-scalp-eurusd-001",
        "preregistration_id": "prereg-scalp-eurusd-001",
        "dataset_sha256": "a" * 64,
    }
    args.update(overrides)
    return registry.append(**args)


def test_receipt_replays_from_stored_observations_and_never_certifies(tmp_path):
    registry = CalibrationReceiptRegistry(str(tmp_path / "calibration.sqlite3"))
    receipt = register(registry)
    assert receipt["report"]["observations"] == 240
    assert receipt["receipt_status"] == "DESCRIPTIVE_OOS_RECEIPT_NOT_CERTIFIED"
    assert receipt["report"]["calibration_status"] == "NOT_CERTIFIED"
    assert receipt["independent_replication"] == "REQUIRED"
    assert receipt["model_promotion"] == "FORBIDDEN"
    assert registry.get(receipt["receipt_id"]) == receipt
    assert registry.verify()["receipts_verified"] == 1


def test_small_or_unqualified_sample_cannot_issue_receipt(tmp_path):
    registry = CalibrationReceiptRegistry(str(tmp_path / "calibration.sqlite3"))
    with pytest.raises(CalibrationReceiptError, match="insufficient"):
        register(registry, observations=observations(40))


def test_holdout_cannot_be_reused_for_a_different_evaluation(tmp_path):
    registry = CalibrationReceiptRegistry(str(tmp_path / "calibration.sqlite3"))
    first = register(registry)
    repeated = register(registry)
    assert first["receipt_id"] == repeated["receipt_id"]
    changed = observations()
    changed[0]["predicted_probability"] = 0.7
    with pytest.raises(CalibrationHoldoutReuseError):
        register(registry, observations=changed, model_version="v2")


def test_registry_is_append_only_and_detects_payload_tampering(tmp_path):
    path = tmp_path / "calibration.sqlite3"
    registry = CalibrationReceiptRegistry(str(path))
    receipt = register(registry)
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE calibration_receipts SET receipt_json='{}' WHERE receipt_id=?",
                       (receipt["receipt_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM calibration_receipts WHERE receipt_id=?",
                       (receipt["receipt_id"],))
        row = db.execute("SELECT receipt_json FROM calibration_receipts WHERE receipt_id=?",
                         (receipt["receipt_id"],)).fetchone()
        altered = json.loads(row[0])
        altered["report"]["brier_score"] = 0.0
        db.execute("DROP TRIGGER calibration_receipts_no_update")
        db.execute("UPDATE calibration_receipts SET receipt_json=? WHERE receipt_id=?",
                   (json.dumps(altered), receipt["receipt_id"]))
    with pytest.raises(RuntimeError, match="integrity"):
        registry.get(receipt["receipt_id"])


@pytest.mark.parametrize("changes", [
    {"family": "INDEPENDENT_AI"},
    {"dataset_sha256": "not-a-digest"},
    {"holdout_id": ""},
    {"preregistration_id": ""},
])
def test_registry_requires_real_scope_and_provenance_fields(tmp_path, changes):
    registry = CalibrationReceiptRegistry(str(tmp_path / "calibration.sqlite3"))
    with pytest.raises(CalibrationReceiptError):
        register(registry, **changes)
