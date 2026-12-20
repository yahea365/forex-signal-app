from datetime import datetime, timedelta, timezone
import hashlib
import json

import pytest

from app.research.candidate_evidence_artifact import build_registered_candidate_artifact


def evidence_sha(record):
    encoded = json.dumps(record, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def fixture_chain():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = [{
        "timestamp": (start + timedelta(hours=i)).isoformat(),
        "open": 1.0 + i / 10000,
        "high": 1.001 + i / 10000,
        "low": 0.999 + i / 10000,
        "close": 1.0005 + i / 10000,
    } for i in range(120)]
    snapshot = {
        "snapshot_id": "snapshot-1", "symbol": "EURUSD", "timeframe": "M5",
        "source": "licensed-feed", "source_timestamp": candles[-1]["timestamp"],
        "source_license_ref": "license-v1", "provider_dataset_id": "EURUSD-M5-v1",
        "candles": candles,
    }
    snapshot_encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False, allow_nan=False)
    snapshot["checksum_sha256"] = hashlib.sha256(snapshot_encoded.encode("utf-8")).hexdigest()
    method = "method_id=alpha-v1\\nformula=close[t]-close[t-1]"
    prereg = {
        "preregistration_id": "science-1", "preregistration_sha256": "b" * 64,
        "specification": {
            "method_id": "alpha-v1", "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
            "method_definition": method, "family": "SWING",
            "data_plan": {"provider": "licensed-feed", "license_reference": "license-v1",
                          "dataset_version": "EURUSD-M5-v1"},
            "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                           "slippage_bps": 0.2, "swap_bps": 0.1},
            "planned_holding_period_bars": 3,
            "temporal_split": {"training_window": "train", "purge_gap": "3 bars",
                               "oos_window": "OOS folds", "holdout_policy": "sealed"},
        },
    }
    grid = {
        "grid_id": "grid-1", "grid_sha256": "d" * 64,
        "specification": {
            "scientific_preregistration_id": "science-1",
            "scientific_preregistration_sha256": "b" * 64,
            "snapshot_id": "snapshot-1", "snapshot_sha256": snapshot["checksum_sha256"],
            "family": "SWING", "method_id": "alpha-v1",
            "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
            "candidate_grid": [{"fast": 5, "slow": 12, "hypothesis_id": "alpha-primary"}],
            "hold_bars": 3, "purge_gap_bars": 3,
            "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                           "slippage_bps": 0.2, "swap_bps": 0.1},
        },
    }
    folds = [
        {"fold": 0, "train_end_index_exclusive": 10,
         "latest_possible_train_signal_origin": 6, "latest_train_label_end_index": 9,
         "first_oos_signal_origin": 10, "first_oos_entry_index": 11,
         "test_end_index_exclusive": 30, "purge_gap_observations": 3},
        {"fold": 1, "train_end_index_exclusive": 30,
         "latest_possible_train_signal_origin": 26, "latest_train_label_end_index": 29,
         "first_oos_signal_origin": 30, "first_oos_entry_index": 31,
         "test_end_index_exclusive": 115, "purge_gap_observations": 3},
    ]
    observations = [
        {"fold": 0, "bar_index": 12, "timestamp": candles[12]["timestamp"],
         "gross_return_bps": 1.0, "net_return_bps": 0.5},
        {"fold": 1, "bar_index": 82, "timestamp": candles[82]["timestamp"],
         "gross_return_bps": 2.0, "net_return_bps": 1.5},
    ]
    for item in observations:
        item["date_cluster"] = item["timestamp"][:10]
    record = {
        "grid_id": "grid-1", "grid_sha256": "d" * 64,
        "scientific_preregistration_id": "science-1",
        "scientific_preregistration_sha256": "b" * 64,
        "snapshot_id": "snapshot-1", "snapshot_sha256": snapshot["checksum_sha256"],
        "hypothesis_id": "alpha-primary", "candidate": {"fast": 5, "slow": 12},
        "family": "SWING", "source": "licensed-feed",
        "source_license_ref": "license-v1", "provider_dataset_id": "EURUSD-M5-v1",
        "costs_bps": {"spread": 0.2, "commission": 0.1, "slippage": 0.2, "swap": 0.1},
        "hold_bars": 3, "folds": folds, "observations": observations,
        "evaluation_status": "REJECTED_OR_INSUFFICIENT",
    }
    return record, grid, snapshot, prereg


def test_artifact_is_derived_from_fully_linked_server_records():
    record, grid, snapshot, prereg = fixture_chain()
    artifact = build_registered_candidate_artifact(
        "evidence-1", evidence_sha(record), record, grid, snapshot, prereg)
    assert artifact["source_snapshot_id"] == "snapshot-1"
    assert artifact["source_snapshot_sha256"] == snapshot["checksum_sha256"]
    assert artifact["candidate_evidence_id"] == "evidence-1"
    assert artifact["bar_indices"] == [12, 82]
    assert artifact["observation_fold_ids"] == [0, 1]
    assert artifact["gross_returns_bps"] == [1.0, 2.0]
    assert artifact["net_returns_bps"] == [0.5, 1.5]
    assert artifact["snapshot_payload"]["source_snapshot_sha256"] == snapshot["checksum_sha256"]


@pytest.mark.parametrize("mutation", ["snapshot", "provider", "license", "dataset", "costs", "purge"])
def test_artifact_builder_rejects_broken_reference_chain(mutation):
    record, grid, snapshot, prereg = fixture_chain()
    if mutation == "snapshot":
        snapshot["snapshot_id"] = "other"
    elif mutation == "provider":
        snapshot["source"] = "unregistered-provider"
    elif mutation == "license":
        snapshot["source_license_ref"] = "other-license"
    elif mutation == "dataset":
        snapshot["provider_dataset_id"] = "other-dataset"
    elif mutation == "costs":
        record["costs_bps"]["spread"] = 9.0
    elif mutation == "purge":
        grid["specification"]["purge_gap_bars"] = 2
    with pytest.raises(ValueError):
        build_registered_candidate_artifact(
            "evidence-1", evidence_sha(record), record, grid, snapshot, prereg)


def test_artifact_builder_rejects_timestamp_not_in_snapshot():
    record, grid, snapshot, prereg = fixture_chain()
    record["observations"][0]["timestamp"] = "2026-01-03T00:00:00+00:00"
    with pytest.raises(ValueError, match="timestamp"):
        build_registered_candidate_artifact(
            "evidence-1", evidence_sha(record), record, grid, snapshot, prereg)


def test_artifact_carries_optional_invention_reference_without_inventing_one():
    record, grid, snapshot, prereg = fixture_chain()
    prereg["specification"]["invention_id"] = "a" * 64
    mapping = "Research variant only; no semantic equivalence is asserted."
    prereg["specification"]["invention_method_binding"] = {
        "contract_version": "imi-invention-method-binding-v1",
        "invention_id": "a" * 64,
        "method_id": prereg["specification"]["method_id"],
        "method_sha256": prereg["specification"]["method_sha256"],
        "relation": "RESEARCH_VARIANT",
        "mapping_statement": mapping,
        "mapping_sha256": hashlib.sha256(mapping.encode()).hexdigest(),
        "limitations": ["Pending independent review."],
    }
    artifact = build_registered_candidate_artifact(
        "evidence-1", evidence_sha(record), record, grid, snapshot, prereg)
    assert artifact["invention_id"] == "a" * 64
    assert artifact["invention_linkage_status"] == "REGISTERED_REFERENCE_PENDING_CHAIN_REVIEW"
    assert artifact["method_binding_status"] == "DECLARED_PENDING_INDEPENDENT_REVIEW"

    prereg["specification"].pop("invention_id")
    artifact = build_registered_candidate_artifact(
        "evidence-1", evidence_sha(record), record, grid, snapshot, prereg)
    assert "invention_id" not in artifact
    assert artifact["invention_linkage_status"] == "UNLINKED_LEGACY"
