import hashlib
import json
import pytest

from app.research.scientific_preregistration_registry import (
    CONTRACT_VERSION, ScientificPreregistrationRegistry,
)


def valid_spec():
    method = "method_id=alpha\nformula=close[t]-close[t-1]"
    return {
        "contract_version": CONTRACT_VERSION,
        "method_id": "alpha-v1",
        "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
        "method_definition": method,
        "family": "SWING",
        "hypothesis": "Net expectancy after all costs is positive on the frozen OOS period.",
        "primary_metric": "mean_net_return_bps",
        "alpha": 0.05,
        "minimum_observations": 100,
        "minimum_independent_clusters": 30,
        "planned_looks": 1,
        "bootstrap_replicates": 2000,
        "bootstrap_block_length": 8,
        "bootstrap_seed": 123456,
        "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                       "slippage_bps": 0.2, "swap_bps": 0.1},
        "data_plan": {"provider": "licensed-feed", "license_reference": "license-v1",
                      "dataset_version": "EURUSD-M5-2026-01",
                      "snapshot_policy": "content-addressed immutable snapshots"},
        "temporal_split": {"training_window": "2022-2024", "purge_gap": "3 bars",
                           "oos_window": "2025", "holdout_policy": "sealed final holdout"},
        "multiple_testing": {"method": "Holm", "hypothesis_family": "predeclared methods v1",
                             "family_preregistration_id": "family-record-1",
                             "family_preregistration_sha256": "a" * 64,
                             "primary_hypothesis_id": "alpha-primary"},
    }


def test_preregistration_is_content_addressed_and_immutable(tmp_path):
    registry = ScientificPreregistrationRegistry(str(tmp_path / "studies.sqlite"))
    first = registry.append(valid_spec())
    assert first["immutable"] is True
    loaded = registry.get(first["preregistration_id"])
    assert loaded["preregistration_sha256"] == first["preregistration_sha256"]
    assert loaded["specification"] == valid_spec()
    with pytest.raises(ValueError, match="identical"):
        registry.append(valid_spec())


@pytest.mark.parametrize("field,value", [
    ("contract_version", "unversioned"),
    ("method_definition", ""),
    ("method_definition", "changed without updating digest"),
    ("hypothesis", ""),
    ("primary_metric", ""),
    ("alpha", 1.0),
    ("minimum_observations", 1),
    ("planned_looks", 0),
    ("bootstrap_replicates", 999),
    ("bootstrap_block_length", 1),
    ("bootstrap_seed", "not-an-integer"),
    ("data_plan", {}),
    ("temporal_split", {}),
    ("temporal_split", {"training_window": "2022-2024", "purge_gap": "0 bars",
                        "oos_window": "2025", "holdout_policy": "sealed"}),
    ("temporal_split", {"training_window": "2022-2024", "purge_gap": "three bars",
                        "oos_window": "2025", "holdout_policy": "sealed"}),
    ("multiple_testing", {}),
])
def test_incomplete_preregistration_fails_closed(tmp_path, field, value):
    spec = valid_spec()
    spec[field] = value
    registry = ScientificPreregistrationRegistry(str(tmp_path / "studies.sqlite"))
    with pytest.raises(ValueError):
        registry.append(spec)


def test_preregistration_digest_detects_storage_tampering(tmp_path):
    registry = ScientificPreregistrationRegistry(str(tmp_path / "studies.sqlite"))
    item = registry.append(valid_spec())
    import sqlite3
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER scientific_preregistrations_no_update")
        db.execute("UPDATE scientific_preregistrations SET preregistration_json=? WHERE preregistration_id=?",
                   (json.dumps({"modified": True}), item["preregistration_id"]))
    with pytest.raises(RuntimeError, match="digest integrity"):
        registry.get(item["preregistration_id"])



def test_preregistration_sqlite_ledger_rejects_update_and_delete(tmp_path):
    import sqlite3
    registry = ScientificPreregistrationRegistry(str(tmp_path / "append-only.sqlite"))
    item = registry.append(valid_spec())
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE scientific_preregistrations SET family='SCALP' WHERE preregistration_id=?",
                       (item["preregistration_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM scientific_preregistrations WHERE preregistration_id=?",
                       (item["preregistration_id"],))


def test_invention_method_binding_is_versioned_digest_bound_and_non_confirmatory(tmp_path):
    spec = valid_spec()
    spec["invention_id"] = "a" * 64
    mapping = "The method is a research variant; semantic equivalence is not asserted."
    spec["invention_method_binding"] = {
        "contract_version": "imi-invention-method-binding-v1",
        "invention_id": spec["invention_id"],
        "method_id": spec["method_id"],
        "method_sha256": spec["method_sha256"],
        "relation": "RESEARCH_VARIANT",
        "mapping_statement": mapping,
        "mapping_sha256": hashlib.sha256(mapping.encode("utf-8")).hexdigest(),
        "limitations": ["Declaration only; independent reviewer approval is still required."],
    }
    registry = ScientificPreregistrationRegistry(str(tmp_path / "binding.sqlite"))
    created = registry.append(spec)
    assert created["specification"]["invention_method_binding"]["relation"] == "RESEARCH_VARIANT"

    bad_digest = dict(spec)
    bad_digest["invention_method_binding"] = dict(spec["invention_method_binding"],
        mapping_sha256="b" * 64)
    with pytest.raises(ValueError, match="digest"):
        registry.append(bad_digest)

    bad_identity = dict(spec)
    bad_identity["invention_method_binding"] = dict(spec["invention_method_binding"],
        method_id="different-method")
    with pytest.raises(ValueError, match="exact frozen"):
        registry.append(bad_identity)


def test_sandbox_linkage_requires_method_binding_declaration(tmp_path):
    spec = valid_spec()
    spec["invention_id"] = "a" * 64
    spec["invention_assessment_id"] = "b" * 64
    spec["invention_evidence_sha256"] = "c" * 64
    registry = ScientificPreregistrationRegistry(str(tmp_path / "sandbox-binding.sqlite"))
    with pytest.raises(ValueError, match="method binding declaration"):
        registry.append(spec)
