from datetime import datetime, timedelta, timezone
import hashlib

from fastapi.testclient import TestClient

from app.data.snapshot_registry import SnapshotRegistry
from app.research.registry import ExperimentRegistry
from app.research.parameter_grid_registry import (
    CONTRACT_VERSION as GRID_CONTRACT,
    SELECTION_RULE,
    ParameterGridPreregistrationRegistry,
)
from app.research.scientific_preregistration_registry import (
    CONTRACT_VERSION as SCIENCE_CONTRACT,
    ScientificPreregistrationRegistry,
)
from app.research.multiplicity_registry import MultiplicityFamilyRegistry


def make_scientific_spec(family_receipt):
    method = "method_id=alpha-v1\nformula=close[t]-close[t-1]"
    return {
        "contract_version": SCIENCE_CONTRACT,
        "method_id": "alpha-v1",
        "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
        "method_definition": method,
        "family": "SWING",
        "hypothesis": "The frozen method has positive net expectancy on untouched OOS bars.",
        "primary_metric": "mean_net_return_bps",
        "alpha": 0.05,
        "minimum_observations": 100,
        "minimum_independent_clusters": 30,
        "planned_looks": 1,
        "bootstrap_replicates": 2000,
        "bootstrap_block_length": 8,
        "bootstrap_seed": 123456,
        "planned_holding_period_bars": 3,
        "cost_model": {
            "spread_bps": 0.2, "commission_bps": 0.1,
            "slippage_bps": 0.2, "swap_bps": 0.1,
        },
        "data_plan": {
            "provider": "trusted-feed",
            "license_reference": "license-v1",
            "dataset_version": "EURUSD-M5-v1",
            "snapshot_policy": "immutable-content-addressed",
        },
        "temporal_split": {
            "training_window": "expanding",
            "purge_gap": "3 bars",
            "oos_window": "chronological-folds",
            "holdout_policy": "untouched OOS folds",
        },
        "multiple_testing": {
            "method": "Holm",
            "hypothesis_family": "alpha-v1-candidate-grid",
            "family_preregistration_id": family_receipt["family_id"],
            "family_preregistration_sha256": family_receipt["spec_sha256"],
            "primary_hypothesis_id": "candidate-5-12",
        },
    }


def make_snapshot():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for i in range(120):
        price = 1.1 + i * 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=i)).isoformat(),
            "open": price,
            "high": price + 0.0002,
            "low": price - 0.0002,
            "close": price + 0.00005,
        })
    return {
        "snapshot_id": "snapshot-eurusd-m5-001",
        "symbol": "EURUSD",
        "timeframe": "M5",
        "source": "trusted-feed",
        "source_timestamp": (start + timedelta(minutes=121)).isoformat(),
        "source_license_ref": "license-v1",
        "provider_dataset_id": "EURUSD-M5-v1",
        "candles": candles,
    }


def setup_api(monkeypatch, tmp_path):
    import app.main as main
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SNAPSHOTS", SnapshotRegistry(str(tmp_path / "snapshots.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_PREREGISTRATIONS",
        ScientificPreregistrationRegistry(str(tmp_path / "science.sqlite")))
    monkeypatch.setattr(main, "PARAMETER_GRIDS",
        ParameterGridPreregistrationRegistry(str(tmp_path / "grids.sqlite")))
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
        MultiplicityFamilyRegistry(str(tmp_path / "multiplicity.sqlite")))
    monkeypatch.setattr(main, "EXPERIMENTS", ExperimentRegistry(str(tmp_path / "experiments.sqlite")))
    family_receipt = main.MULTIPLICITY_FAMILIES.append({
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm",
        "alpha": 0.05,
        "hypothesis_ids": ["candidate-5-12", "candidate-8-18", "candidate-10-24"],
        "selection_protocol": "All candidates are named and frozen before any OOS results are inspected.",
    })
    registered = main.SCIENTIFIC_PREREGISTRATIONS.append(make_scientific_spec(family_receipt))
    snapshot = make_snapshot()
    stored = main.SNAPSHOTS.save(snapshot)
    return main, registered, snapshot, stored


def make_grid_spec(registered, stored):
    return {
        "contract_version": GRID_CONTRACT,
        "scientific_preregistration_id": registered["preregistration_id"],
        "scientific_preregistration_sha256": registered["preregistration_sha256"],
        "method_id": "alpha-v1",
        "method_sha256": hashlib.sha256(
            b"method_id=alpha-v1\nformula=close[t]-close[t-1]"
        ).hexdigest(),
        "family": "SWING",
        "snapshot_id": stored["snapshot_id"],
        "snapshot_sha256": stored["checksum_sha256"],
        "candidate_grid": [
            {"fast": 5, "slow": 12, "hypothesis_id": "candidate-5-12"},
            {"fast": 8, "slow": 18, "hypothesis_id": "candidate-8-18"},
            {"fast": 10, "slow": 24, "hypothesis_id": "candidate-10-24"},
        ],
        "folds": 3,
        "min_oos_trades": 30,
        "hold_bars": 3,
        "purge_gap_bars": 3,
        "selection_rule": SELECTION_RULE,
        "cost_model": {
            "spread_bps": 0.2, "commission_bps": 0.1,
            "slippage_bps": 0.2, "swap_bps": 0.1,
        },
        "data_plan": {
            "provider": "trusted-feed",
            "license_reference": "license-v1",
            "dataset_version": "EURUSD-M5-v1",
        },
    }


def test_parameter_grid_api_binds_science_snapshot_and_runs_frozen_grid(monkeypatch, tmp_path):
    main, registered, snapshot, stored = setup_api(monkeypatch, tmp_path)
    client = TestClient(main.app)
    payload = {"specification": make_grid_spec(registered, stored)}
    created = client.post("/api/research/parameter-grid-preregistrations", json=payload)
    assert created.status_code == 200, created.text
    item = created.json()
    assert item["status"] == "PREREGISTERED_RESEARCH_ONLY"
    assert item["confirmatory_status"] == "BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE"

    listing = client.get("/api/research/parameter-grid-preregistrations")
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 1

    captured = {}
    def fake_evaluate(snapshot_arg, family, **kwargs):
        captured.update({"snapshot": snapshot_arg, "family": family, **kwargs})
        return {
            "family": family, "symbol": snapshot_arg["symbol"],
            "snapshot_id": snapshot_arg["snapshot_id"], "status": "RESEARCH_SCREEN",
        }
    monkeypatch.setattr(main, "evaluate_walk_forward", fake_evaluate)
    response = client.post(
        f"/api/research/snapshots/{snapshot['snapshot_id']}/evaluate-preregistered-grid",
        json={"grid_id": item["grid_id"]},
    )
    assert response.status_code == 200, response.text
    assert captured["family"] == "SWING"
    assert captured["parameter_candidates"] == ((5, 12), (8, 18), (10, 24))
    assert captured["folds"] == 3
    assert captured["min_oos_trades"] == 30
    assert captured["include_return_samples"] is False
    assert response.json()["confirmatory_status"] == (
        "BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE_AND_MULTIPLICITY_BINDING"
    )


def test_parameter_grid_api_rejects_snapshot_digest_mismatch(monkeypatch, tmp_path):
    main, registered, _, stored = setup_api(monkeypatch, tmp_path)
    client = TestClient(main.app)
    spec = make_grid_spec(registered, stored)
    spec["snapshot_sha256"] = "f" * 64
    response = client.post("/api/research/parameter-grid-preregistrations",
                           json={"specification": spec})
    assert response.status_code == 409
    assert "checksum" in response.text.lower()


def test_parameter_grid_api_rejects_unregistered_scientific_plan(monkeypatch, tmp_path):
    main, _, _, stored = setup_api(monkeypatch, tmp_path)
    client = TestClient(main.app)
    spec = make_grid_spec(
        {"preregistration_id": "missing", "preregistration_sha256": "a" * 64},
        stored,
    )
    response = client.post("/api/research/parameter-grid-preregistrations",
                           json={"specification": spec})
    assert response.status_code == 404



def test_parameter_grid_api_rejects_candidate_ids_outside_frozen_multiplicity_family(monkeypatch, tmp_path):
    main, registered, _, stored = setup_api(monkeypatch, tmp_path)
    client = TestClient(main.app)
    spec = make_grid_spec(registered, stored)
    spec["candidate_grid"][1]["hypothesis_id"] = "unregistered-candidate"
    response = client.post("/api/research/parameter-grid-preregistrations",
                           json={"specification": spec})
    assert response.status_code == 422
    assert "one-to-one" in response.text.lower()
