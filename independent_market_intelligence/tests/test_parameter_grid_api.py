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



def test_candidate_evidence_endpoint_persists_one_frozen_hypothesis(monkeypatch, tmp_path):
    import app.main as main_module
    from app.research.parameter_candidate_evidence_registry import ParameterCandidateEvidenceRegistry
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
    from app.research.mathematical_verification_registry import MathematicalVerificationRegistry

    main, registered, snapshot, stored = setup_api(monkeypatch, tmp_path)
    monkeypatch.setattr(main, "PARAMETER_CANDIDATE_EVIDENCE",
        ParameterCandidateEvidenceRegistry(str(tmp_path / "candidate-evidence.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS",
        ScientificAssessmentRegistry(str(tmp_path / "candidate-assessments.sqlite")))
    monkeypatch.setattr(main, "MATH_VERIFICATIONS",
        MathematicalVerificationRegistry(str(tmp_path / "math-receipts.sqlite")))
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "trusted-feed")
    client = TestClient(main.app)
    grid_response = client.post(
        "/api/research/parameter-grid-preregistrations",
        json={"specification": make_grid_spec(registered, stored)})
    assert grid_response.status_code == 200, grid_response.text
    grid = grid_response.json()

    def fake_evaluate(snapshot_arg, family, **kwargs):
        assert kwargs["parameter_candidates"] == ((5, 12),)
        assert kwargs["include_return_samples"] is True
        return {
            "status": "REJECTED_OR_INSUFFICIENT",
            "oos_trades": 2,
            "net_return": -0.5,
            "baseline_net_return": 0.1,
            "evidence": {"mathematical_validity": True},
            "gate_reasons": ["data_sufficiency"],
            "block_bootstrap": {"candidate_results": {"5:12": {"observations": 2}}},
            "temporal_fold_boundaries": [
                {"fold": 0, "train_end_index_exclusive": 20,
                 "latest_possible_train_signal_origin": 16, "latest_train_label_end_index": 19,
                 "first_oos_signal_origin": 20, "first_oos_entry_index": 21,
                 "test_end_index_exclusive": 60, "purge_gap_observations": 3},
                {"fold": 1, "train_end_index_exclusive": 60,
                 "latest_possible_train_signal_origin": 56, "latest_train_label_end_index": 59,
                 "first_oos_signal_origin": 60, "first_oos_entry_index": 61,
                 "test_end_index_exclusive": 120, "purge_gap_observations": 3},
            ],
            "candidate_oos_evidence": [{
                "fast": 5, "slow": 12,
                "observations": [
                    {"fold": 0, "bar_index": 30, "timestamp": snapshot_arg["candles"][30]["timestamp"],
                     "gross_return_bps": 1.0, "net_return_bps": 0.4, "date_cluster": "2026-01-01"},
                    {"fold": 1, "bar_index": 80, "timestamp": snapshot_arg["candles"][80]["timestamp"],
                     "gross_return_bps": 1.0, "net_return_bps": 0.4, "date_cluster": "2026-01-01"},
                ],
            }],
        }

    monkeypatch.setattr(main, "evaluate_walk_forward", fake_evaluate)
    response = client.post(
        f"/api/research/parameter-grid-preregistrations/{grid['grid_id']}/candidate-evidence",
        json={"hypothesis_id": "candidate-5-12"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "CANDIDATE_OOS_EVIDENCE_RESEARCH_ONLY"
    assert result["confirmatory_status"] == "BLOCKED_PENDING_INDEPENDENT_METHOD_AND_FAMILY_REVIEW"
    assert result["record"]["hypothesis_id"] == "candidate-5-12"
    assert len(result["record"]["observations"]) == 2

    repeated = client.post(
        f"/api/research/parameter-grid-preregistrations/{grid['grid_id']}/candidate-evidence",
        json={"hypothesis_id": "candidate-5-12"})
    assert repeated.status_code == 200
    assert repeated.json()["evidence_id"] == result["evidence_id"]

    listed = client.get(
        f"/api/research/parameter-grid-preregistrations/{grid['grid_id']}/candidate-evidence")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1

    assessed = client.post(
        f"/api/research/parameter-grid-preregistrations/{grid['grid_id']}/candidate-evidence/candidate-5-12/assess")
    assert assessed.status_code == 200, assessed.text
    assessment = assessed.json()
    assert assessment["evaluation_scope"] == "CANDIDATE_SCIENTIFIC_RESEARCH_SCREEN_ONLY"
    assert assessment["parameter_candidate_evidence_id"] == result["evidence_id"]
    assert assessment["gates"]["temporal_oos"] is True
    assert assessment["gates"]["data_sufficiency"] is False
    assert assessment["signal_emission"] == "DISABLED"

    resolved = client.post(
        "/api/research/scientific-assessments/registered-candidate-evidence",
        json={"evidence_id": result["evidence_id"]})
    assert resolved.status_code == 200, resolved.text
    resolved_result = resolved.json()
    assert resolved_result["evidence_chain"]["server_resolved"] is True
    assert resolved_result["evidence_chain"]["candidate_evidence_id"] == result["evidence_id"]
    assert resolved_result["evidence_chain"]["source_snapshot_sha256"] == stored["checksum_sha256"]
    assert resolved_result["signal_emission"] == "DISABLED"
    assert resolved_result["promotion"] == "FORBIDDEN"
    assert resolved_result["invention_linkage_status"] == "UNLINKED_LEGACY"
    assert resolved_result["invention_id"] is None


def test_candidate_evidence_endpoint_rejects_unregistered_hypothesis(monkeypatch, tmp_path):
    from app.research.parameter_candidate_evidence_registry import ParameterCandidateEvidenceRegistry
    main, registered, _, stored = setup_api(monkeypatch, tmp_path)
    monkeypatch.setattr(main, "PARAMETER_CANDIDATE_EVIDENCE",
        ParameterCandidateEvidenceRegistry(str(tmp_path / "candidate-evidence.sqlite")))
    client = TestClient(main.app)
    grid_response = client.post(
        "/api/research/parameter-grid-preregistrations",
        json={"specification": make_grid_spec(registered, stored)})
    grid = grid_response.json()
    response = client.post(
        f"/api/research/parameter-grid-preregistrations/{grid['grid_id']}/candidate-evidence",
        json={"hypothesis_id": "not-registered"})
    assert response.status_code == 404



def test_complete_family_assessment_refuses_missing_candidate_evidence(monkeypatch, tmp_path):
    from app.research.parameter_candidate_evidence_registry import ParameterCandidateEvidenceRegistry
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
    main, registered, _, stored = setup_api(monkeypatch, tmp_path)
    monkeypatch.setattr(main, "PARAMETER_CANDIDATE_EVIDENCE",
        ParameterCandidateEvidenceRegistry(str(tmp_path / "candidate-evidence.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS",
        ScientificAssessmentRegistry(str(tmp_path / "candidate-assessments.sqlite")))
    client = TestClient(main.app)
    created = client.post(
        "/api/research/parameter-grid-preregistrations",
        json={"specification": make_grid_spec(registered, stored)})
    assert created.status_code == 200, created.text
    grid_id = created.json()["grid_id"]
    response = client.post(
        f"/api/research/parameter-grid-preregistrations/{grid_id}/assess-complete-family")
    assert response.status_code == 422
    assert "every frozen hypothesis" in response.text.lower()



def test_complete_family_assessment_uses_only_all_stored_candidate_assessments(monkeypatch, tmp_path):
    import hashlib
    from datetime import datetime
    from app.research.parameter_candidate_evidence_registry import ParameterCandidateEvidenceRegistry
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry

    main, registered, snapshot, stored = setup_api(monkeypatch, tmp_path)
    evidence_registry = ParameterCandidateEvidenceRegistry(str(tmp_path / "candidate-evidence.sqlite"))
    assessments = ScientificAssessmentRegistry(str(tmp_path / "candidate-assessments.sqlite"))
    monkeypatch.setattr(main, "PARAMETER_CANDIDATE_EVIDENCE", evidence_registry)
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS", assessments)
    monkeypatch.setattr(main, "MULTIPLICITY_ASSESSMENTS",
        MultiplicityAssessmentRegistry(str(tmp_path / "multiplicity-assessments.sqlite")))
    client = TestClient(main.app)
    created = client.post(
        "/api/research/parameter-grid-preregistrations",
        json={"specification": make_grid_spec(registered, stored)})
    assert created.status_code == 200, created.text
    grid = created.json()
    family = main.MULTIPLICITY_FAMILIES.get(
        registered["specification"]["multiple_testing"]["family_preregistration_id"])
    gates = {"mathematical_validity": True, "data_sufficiency": True,
             "temporal_oos": True, "net_economic_validity": True,
             "statistical_validity": False}
    for candidate, raw_p in zip(
        make_grid_spec(registered, stored)["candidate_grid"], (0.01, 0.02, 0.15)
    ):
        timestamps = [snapshot["candles"][30]["timestamp"], snapshot["candles"][80]["timestamp"]]
        record = {
            "grid_id": grid["grid_id"], "grid_sha256": grid["grid_sha256"],
            "scientific_preregistration_id": registered["preregistration_id"],
            "scientific_preregistration_sha256": registered["preregistration_sha256"],
            "snapshot_id": stored["snapshot_id"], "snapshot_sha256": stored["checksum_sha256"],
            "hypothesis_id": candidate["hypothesis_id"],
            "candidate": {"fast": candidate["fast"], "slow": candidate["slow"]},
            "family": "SWING", "source": "trusted-feed",
            "source_license_ref": "license-v1", "provider_dataset_id": "EURUSD-M5-v1",
            "costs_bps": {"spread": 0.2, "commission": 0.1, "slippage": 0.2, "swap": 0.1},
            "hold_bars": 3,
            "folds": [
                {"fold": 0, "train_end_index_exclusive": 20,
                 "latest_possible_train_signal_origin": 16, "latest_train_label_end_index": 19,
                 "first_oos_signal_origin": 20, "first_oos_entry_index": 21,
                 "test_end_index_exclusive": 60, "purge_gap_observations": 3},
                {"fold": 1, "train_end_index_exclusive": 60,
                 "latest_possible_train_signal_origin": 56, "latest_train_label_end_index": 59,
                 "first_oos_signal_origin": 60, "first_oos_entry_index": 61,
                 "test_end_index_exclusive": 120, "purge_gap_observations": 3},
            ],
            "observations": [
                {"fold": 0, "bar_index": 30, "timestamp": timestamps[0],
                 "gross_return_bps": 1.0, "net_return_bps": 0.4, "date_cluster": "2026-01-01"},
                {"fold": 1, "bar_index": 80, "timestamp": timestamps[1],
                 "gross_return_bps": 1.0, "net_return_bps": 0.4, "date_cluster": "2026-01-01"},
            ],
            "evaluation_status": "RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW",
        }
        evidence = evidence_registry.append(record)
        artifact_sha = hashlib.sha256(candidate["hypothesis_id"].encode()).hexdigest()
        assessments.append({
            "artifact_sha256": artifact_sha,
            "preregistration_sha256": registered["preregistration_sha256"],
            "status": "RESEARCH_ONLY_BLOCKED", "gates": gates,
            "registered_preregistration_id": registered["preregistration_id"],
            "primary_hypothesis_id": candidate["hypothesis_id"],
            "multiplicity_family_preregistration_id": family["family_id"],
            "multiplicity_family_preregistration_sha256": family["spec_sha256"],
            "parameter_grid_id": grid["grid_id"],
            "parameter_candidate_evidence_id": evidence["evidence_id"],
            "parameter_candidate_evidence_sha256": evidence["evidence_sha256"],
            "details": {"raw_p_value_one_sided": raw_p},
        })
    response = client.post(
        f"/api/research/parameter-grid-preregistrations/{grid['grid_id']}/assess-complete-family")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["result"]["family_complete"] is True
    assert result["result"]["correction_method"] == "holm"
    assert result["result"]["hypotheses"] == sorted(
        item["hypothesis_id"] for item in make_grid_spec(registered, stored)["candidate_grid"])
    assert result["immutable"] is True
