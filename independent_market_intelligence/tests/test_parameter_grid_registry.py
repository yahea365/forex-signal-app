import hashlib
import json
import sqlite3
import pytest

from app.research.parameter_grid_registry import (
    CONTRACT_VERSION, FAMILY_HOLD_BARS, SELECTION_RULE,
    ParameterGridPreregistrationRegistry,
)


def valid_spec():
    return {
        "contract_version": CONTRACT_VERSION,
        "scientific_preregistration_id": "science-record-1",
        "scientific_preregistration_sha256": "a" * 64,
        "method_id": "method-alpha-v1",
        "method_sha256": "b" * 64,
        "family": "SWING",
        "snapshot_id": "snapshot-eurusd-m5-001",
        "snapshot_sha256": "c" * 64,
        "candidate_grid": [
            {"fast": 5, "slow": 12, "hypothesis_id": "candidate-5-12"},
            {"fast": 8, "slow": 18, "hypothesis_id": "candidate-8-18"},
            {"fast": 10, "slow": 24, "hypothesis_id": "candidate-10-24"},
        ],
        "folds": 3,
        "min_oos_trades": 30,
        "hold_bars": FAMILY_HOLD_BARS["SWING"],
        "purge_gap_bars": FAMILY_HOLD_BARS["SWING"],
        "selection_rule": SELECTION_RULE,
        "cost_model": {
            "spread_bps": 0.2, "commission_bps": 0.1,
            "slippage_bps": 0.2, "swap_bps": 0.1,
        },
        "data_plan": {
            "provider": "licensed-feed",
            "license_reference": "license-v1",
            "dataset_version": "EURUSD-M5-2026-01",
        },
    }


def test_parameter_grid_is_content_addressed_and_immutable(tmp_path):
    registry = ParameterGridPreregistrationRegistry(str(tmp_path / "grids.sqlite"))
    first = registry.append(valid_spec())
    loaded = registry.get(first["grid_id"])
    assert loaded["grid_sha256"] == first["grid_sha256"]
    assert loaded["specification"] == valid_spec()
    assert first["confirmatory_status"] == "BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE"
    with pytest.raises(ValueError, match="identical"):
        registry.append(valid_spec())


@pytest.mark.parametrize("mutate", [
    lambda s: s.update(contract_version="wrong"),
    lambda s: s.update(candidate_grid=[{"fast": 5, "slow": 12}]),
    lambda s: s.update(candidate_grid=[
        {"fast": 5, "slow": 12, "hypothesis_id": "duplicate"},
        {"fast": 8, "slow": 18, "hypothesis_id": "duplicate"}]),
    lambda s: s.update(candidate_grid=[
        {"fast": True, "slow": 12, "hypothesis_id": "bad-1"},
        {"fast": 8, "slow": 18, "hypothesis_id": "bad-2"}]),
    lambda s: s.update(candidate_grid=[
        {"fast": 12, "slow": 5, "hypothesis_id": "bad-1"},
        {"fast": 8, "slow": 18, "hypothesis_id": "bad-2"}]),
    lambda s: s.update(folds=True),
    lambda s: s.update(folds=1),
    lambda s: s.update(min_oos_trades=0),
    lambda s: s.update(hold_bars=1),
    lambda s: s.update(purge_gap_bars=2),
    lambda s: s.update(selection_rule="adaptive-after-OOS"),
    lambda s: s.update(snapshot_sha256="not-a-digest"),
    lambda s: s.update(cost_model={"spread_bps": float("nan"), "commission_bps": 0,
                                  "slippage_bps": 0, "swap_bps": 0}),
    lambda s: s.update(data_plan={"provider": "x"}),
    lambda s: s.update(unreviewed_extra_field=True),
])
def test_invalid_parameter_grid_fails_closed(tmp_path, mutate):
    spec = valid_spec()
    mutate(spec)
    registry = ParameterGridPreregistrationRegistry(str(tmp_path / "grids.sqlite"))
    with pytest.raises(ValueError):
        registry.append(spec)


def test_parameter_grid_read_detects_digest_tampering(tmp_path):
    registry = ParameterGridPreregistrationRegistry(str(tmp_path / "grids.sqlite"))
    item = registry.append(valid_spec())
    with sqlite3.connect(registry.path) as db:
        # Simulate privileged out-of-band storage corruption. Normal application
        # writes remain blocked by the append-only trigger (covered separately).
        db.execute("DROP TRIGGER parameter_grid_no_update")
        db.execute("UPDATE parameter_grid_preregistrations SET specification_json=? WHERE grid_id=?",
                   (json.dumps({"tampered": True}), item["grid_id"]))
    with pytest.raises(RuntimeError, match="schema or canonicalization integrity failure|digest integrity"):
        registry.get(item["grid_id"])


def test_parameter_grid_table_rejects_update_and_delete(tmp_path):
    registry = ParameterGridPreregistrationRegistry(str(tmp_path / "grids.sqlite"))
    item = registry.append(valid_spec())
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE parameter_grid_preregistrations SET specification_json='{}' WHERE grid_id=?",
                       (item["grid_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM parameter_grid_preregistrations WHERE grid_id=?",
                       (item["grid_id"],))


def test_parameter_grid_read_rejects_schema_invalid_record_even_if_digest_is_recomputed(tmp_path):
    path = tmp_path / "schema-tamper.sqlite"
    registry = ParameterGridPreregistrationRegistry(str(path))
    item = registry.append(valid_spec())
    malformed = {"contract_version":CONTRACT_VERSION}
    encoded = json.dumps(malformed,sort_keys=True,separators=(",",":"),
                         ensure_ascii=False,allow_nan=False)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER parameter_grid_no_update")
        db.execute("UPDATE parameter_grid_preregistrations SET specification_json=?,grid_sha256=? WHERE grid_id=?",
                   (encoded,digest,item["grid_id"]))
    with pytest.raises(RuntimeError, match="schema"):
        registry.get(item["grid_id"])
