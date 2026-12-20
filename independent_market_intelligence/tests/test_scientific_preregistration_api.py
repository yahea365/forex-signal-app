from fastapi.testclient import TestClient

def test_registered_assessment_binds_artifact_to_immutable_plan(monkeypatch, tmp_path):
    import hashlib
    import app.main as main
    from app.research.scientific_assessment_registry import ScientificAssessmentRegistry
    from app.research.scientific_preregistration_registry import ScientificPreregistrationRegistry
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    from app.research.multiplicity_assessment_registry import MultiplicityAssessmentRegistry
    from app.research.scientific_evaluator import _artifact_fingerprint
    monkeypatch.setattr(main, "SCIENTIFIC_ASSESSMENTS",
        ScientificAssessmentRegistry(str(tmp_path / "assessments.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_PREREGISTRATIONS",
        ScientificPreregistrationRegistry(str(tmp_path / "prereg.sqlite")))
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
        MultiplicityFamilyRegistry(str(tmp_path / "families.sqlite")))
    monkeypatch.setattr(main, "MULTIPLICITY_ASSESSMENTS",
        MultiplicityAssessmentRegistry(str(tmp_path / "multiplicity-assessments.sqlite")))
    monkeypatch.setenv("IMI_APPROVED_DATA_SOURCES", "trusted-feed")
    method_definition = "method_id=alpha-v1\\nformula=close[t]-close[t-1]"
    spec = {
        "contract_version": "imi-preregistration-v1",
        "method_id": "alpha-v1",
        "method_sha256": hashlib.sha256(method_definition.encode()).hexdigest(),
        "method_definition": method_definition,
        "family": "SWING",
        "hypothesis": "Frozen hypothesis is evaluated after costs.",
        "primary_metric": "mean_net_return_bps",
        "alpha": 0.05,
        "minimum_observations": 30,
        "minimum_independent_clusters": 10,
        "planned_looks": 1,
        "bootstrap_replicates": 1000,
        "bootstrap_block_length": 5,
        "bootstrap_seed": 20261220,
        "minimum_net_expectancy_bps": 0.1,
        "planned_holding_period_bars": 3,
        "cost_model": {"spread_bps": 0.25, "commission_bps": 0.25,
                       "slippage_bps": 0.25, "swap_bps": 0.25},
        "data_plan": {"provider": "trusted-feed", "license_reference": "license-v1",
                      "dataset_version": "data-v1", "snapshot_policy": "sha256 frozen"},
        "temporal_split": {"training_window": "2022-2023", "purge_gap": "3 bars",
                           "oos_window": "2024", "holdout_policy": "sealed"},
        "multiple_testing": {"method": "Holm", "hypothesis_family": "family-v1"},
    }
    client = TestClient(main.app)
    family_response = client.post("/api/research/multiplicity-families", json={
        "specification": {
            "contract_version": "imi-multiplicity-prereg-v1",
            "correction_method": "holm", "alpha": 0.05,
            "hypothesis_ids": ["alpha-primary", "alpha-secondary"],
            "selection_protocol": "Freeze both hypotheses before results.",
        }
    })
    assert family_response.status_code == 200, family_response.text
    family = family_response.json()
    spec["multiple_testing"] = {
        "method": "Holm", "hypothesis_family": "family-v1",
        "family_preregistration_id": family["family_id"],
        "family_preregistration_sha256": family["spec_sha256"],
        "primary_hypothesis_id": "alpha-primary",
    }
    created = client.post("/api/research/scientific-preregistrations",
                          json={"specification": spec})
    assert created.status_code == 200, created.text
    prereg_id = created.json()["preregistration_id"]
    artifact = {
        "artifact_contract_version": "imi-method-artifact-v1",
        "method_id": "alpha-v1", "method_definition": method_definition,
        "method_sha256": spec["method_sha256"], "dsl_version": "imi-dsl-v1",
        "mathematical_checks": {"no_lookahead": True},
        "source": "trusted-feed", "source_license_ref": "license-v1",
        "provider_dataset_id": "data-v1", "snapshot_sha256": "b" * 64,
        "timestamps": [], "gross_returns_bps": [], "net_returns_bps": [],
        "costs_bps": {"spread": 0.25, "commission": 0.25,
                      "slippage": 0.25, "swap": 0.25}, "folds": [],
        "temporal_protocol": {"training_window": "2022-2023", "purge_gap": "3 bars",
                              "oos_window": "2024", "holdout_policy": "sealed"},
    }
    pre_assessment = client.post(
        "/api/research/scientific-assessments/registered",
        json={"preregistration_id": prereg_id, "artifact": artifact},
    )
    assert pre_assessment.status_code == 200, pre_assessment.text
    assert pre_assessment.json()["registered_preregistration_id"] == prereg_id
    assert pre_assessment.json()["primary_hypothesis_id"] == "alpha-primary"
    assert pre_assessment.json()["gates"]["statistical_validity"] is False
    primary_digest = _artifact_fingerprint(artifact)
    candidate_gates = {"mathematical_validity": True, "data_sufficiency": True,
                       "temporal_oos": True, "net_economic_validity": True,
                       "statistical_validity": False}
    primary_assessment = main.SCIENTIFIC_ASSESSMENTS.append({
        "artifact_sha256": primary_digest, "preregistration_sha256": "a" * 64,
        "status": "RESEARCH_ONLY_BLOCKED", "gates": candidate_gates,
        "registered_preregistration_id": prereg_id, "primary_hypothesis_id": "alpha-primary",
        "multiplicity_family_preregistration_id": family["family_id"],
        "multiplicity_family_preregistration_sha256": family["spec_sha256"],
        "details": {"raw_p_value_one_sided": 0.01},
    })
    secondary_assessment = main.SCIENTIFIC_ASSESSMENTS.append({
        "artifact_sha256": "2" * 64, "preregistration_sha256": "b" * 64,
        "status": "RESEARCH_ONLY_BLOCKED", "gates": candidate_gates,
        "registered_preregistration_id": prereg_id, "primary_hypothesis_id": "alpha-secondary",
        "multiplicity_family_preregistration_id": family["family_id"],
        "multiplicity_family_preregistration_sha256": family["spec_sha256"],
        "details": {"raw_p_value_one_sided": 0.20},
    })
    multiplicity = client.post("/api/research/multiplicity-families/assess", json={
        "family_id": family["family_id"],
        "candidates": [
            {"hypothesis_id": "alpha-primary",
             "evidence_sha256": primary_digest,
             "scientific_assessment_id": primary_assessment["assessment_id"]},
            {"hypothesis_id": "alpha-secondary",
             "evidence_sha256": "2" * 64,
             "scientific_assessment_id": secondary_assessment["assessment_id"]},
        ],
    })
    assert multiplicity.status_code == 200, multiplicity.text
    multiplicity_assessment_id = multiplicity.json()["assessment_id"]
    linked = {"preregistration_id": prereg_id,
              "multiplicity_assessment_id": multiplicity_assessment_id}
    wrong = dict(artifact, method_id="different-method")
    rejected = client.post("/api/research/scientific-assessments/registered",
        json={**linked, "artifact": wrong})
    assert rejected.status_code == 422
    mismatched_cost = dict(artifact, costs_bps={**artifact["costs_bps"], "spread": 9.0})
    response = client.post("/api/research/scientific-assessments/registered",
        json={**linked, "artifact": mismatched_cost})
    assert response.status_code == 422
    mismatched_source = dict(artifact, source="unregistered-feed")
    response = client.post("/api/research/scientific-assessments/registered",
        json={**linked, "artifact": mismatched_source})
    assert response.status_code == 422
    mismatched_temporal = dict(artifact, temporal_protocol={**artifact["temporal_protocol"], "purge_gap": "0"})
    response = client.post("/api/research/scientific-assessments/registered",
        json={**linked, "artifact": mismatched_temporal})
    assert response.status_code == 422
    accepted = client.post("/api/research/scientific-assessments/registered",
        json={**linked, "artifact": artifact})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["preregistration_sha256"] == created.json()["preregistration_sha256"]
    assert accepted.json()["promotion"] == "FORBIDDEN"
    assert accepted.json()["signal_emission"] == "DISABLED"


def test_scientific_preregistration_routes_require_bearer_in_production(monkeypatch, tmp_path):
    import app.main as main
    from app.research.scientific_preregistration_registry import ScientificPreregistrationRegistry
    monkeypatch.setattr(main, "SCIENTIFIC_PREREGISTRATIONS",
        ScientificPreregistrationRegistry(str(tmp_path / "prereg.sqlite")))
    monkeypatch.setattr(main, "ENV", "production")
    monkeypatch.setattr(main, "API_TOKEN", "")
    client = TestClient(main.app)
    response = client.get("/api/research/scientific-preregistrations")
    assert response.status_code == 401
    response = client.post("/api/research/scientific-preregistrations",
                           json={"specification": {}})
    assert response.status_code == 401


def test_scientific_preregistration_resolves_optional_invention_reference(monkeypatch, tmp_path):
    import hashlib
    import app.main as main
    from app.research.invention import generate_inventions
    from app.research.invention_registry import InventionRegistry
    from app.research.scientific_preregistration_registry import ScientificPreregistrationRegistry
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry

    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "INVENTIONS", InventionRegistry(str(tmp_path / "inventions.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_PREREGISTRATIONS",
                        ScientificPreregistrationRegistry(str(tmp_path / "prereg.sqlite")))
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
                        MultiplicityFamilyRegistry(str(tmp_path / "families.sqlite")))

    invention_spec = generate_inventions("SWING", limit=1)[0]
    main.INVENTIONS.add_many([invention_spec])
    family = main.MULTIPLICITY_FAMILIES.append({
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm", "alpha": 0.05,
        "hypothesis_ids": ["alpha-primary", "alpha-secondary"],
        "selection_protocol": "Freeze the full hypothesis family before OOS results.",
    })
    method = "method_id=alpha-v1\\nformula=close[t]-close[t-1]"
    spec = {
        "contract_version": "imi-preregistration-v1",
        "method_id": "alpha-v1",
        "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
        "method_definition": method,
        "invention_id": invention_spec["invention_id"],
        "family": "SWING",
        "hypothesis": "Frozen method has positive net expectancy after all costs.",
        "primary_metric": "mean_net_return_bps",
        "alpha": 0.05, "minimum_observations": 100,
        "minimum_independent_clusters": 30, "planned_looks": 1,
        "bootstrap_replicates": 2000, "bootstrap_block_length": 8,
        "bootstrap_seed": 1234, "planned_holding_period_bars": 3,
        "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                       "slippage_bps": 0.2, "swap_bps": 0.1},
        "data_plan": {"provider": "trusted-feed", "license_reference": "license-v1",
                      "dataset_version": "dataset-v1", "snapshot_policy": "immutable"},
        "temporal_split": {"training_window": "expanding", "purge_gap": "3 bars",
                           "oos_window": "chronological", "holdout_policy": "sealed"},
        "multiple_testing": {
            "method": "Holm", "hypothesis_family": "family-v1",
            "family_preregistration_id": family["family_id"],
            "family_preregistration_sha256": family["spec_sha256"],
            "primary_hypothesis_id": "alpha-primary",
        },
    }
    client = TestClient(main.app)
    response = client.post("/api/research/scientific-preregistrations",
                           json={"specification": spec})
    assert response.status_code == 200, response.text
    assert response.json()["specification"]["invention_id"] == invention_spec["invention_id"]

    mismatched = dict(spec, invention_id="f" * 64)
    rejected = client.post("/api/research/scientific-preregistrations",
                           json={"specification": mismatched})
    assert rejected.status_code == 422
    wrong_family = dict(spec, family="SCALP")
    rejected = client.post("/api/research/scientific-preregistrations",
                           json={"specification": wrong_family})
    assert rejected.status_code == 422


def test_scientific_preregistration_can_bind_verified_sandbox_run(monkeypatch, tmp_path):
    import hashlib
    import json
    import app.main as main
    from app.research.invention import generate_inventions
    from app.research.invention_registry import InventionRegistry
    from app.research.invention_evaluation_registry import InventionEvaluationRegistry
    from app.research.scientific_preregistration_registry import ScientificPreregistrationRegistry
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry

    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "INVENTIONS", InventionRegistry(str(tmp_path / "inventions.sqlite")))
    monkeypatch.setattr(main, "INVENTION_ASSESSMENTS",
                        InventionEvaluationRegistry(str(tmp_path / "sandbox.sqlite")))
    monkeypatch.setattr(main, "SCIENTIFIC_PREREGISTRATIONS",
                        ScientificPreregistrationRegistry(str(tmp_path / "prereg.sqlite")))
    monkeypatch.setattr(main, "MULTIPLICITY_FAMILIES",
                        MultiplicityFamilyRegistry(str(tmp_path / "families.sqlite")))

    invention = generate_inventions("SWING", limit=1)[0]
    main.INVENTIONS.add_many([invention])
    evidence = {
        "snapshot_id": "snapshot-sandbox-1",
        "snapshot_checksum_sha256": "a" * 64,
        "program_sha256": "b" * 64,
        "program": {"dsl_version": "imi-sandbox-dsl-v1"},
    }
    assessment = {
        "invention_id": invention["invention_id"],
        "status": "SANDBOX_EXECUTED_RESEARCH_ONLY",
        "program_sha256": "b" * 64,
        "promotion": "FORBIDDEN",
        "signal_emission": "DISABLED",
    }
    assessment["assessment_id"] = hashlib.sha256(
        json.dumps(assessment, sort_keys=True, separators=(",", ":"),
                   ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()
    sandbox_record = main.INVENTION_ASSESSMENTS.record(
        invention["invention_id"], evidence, assessment)

    family = main.MULTIPLICITY_FAMILIES.append({
        "contract_version": "imi-multiplicity-prereg-v1",
        "correction_method": "holm", "alpha": 0.05,
        "hypothesis_ids": ["alpha-primary", "alpha-secondary"],
        "selection_protocol": "Freeze the full hypothesis family before OOS results.",
    })
    method = "method_id=alpha-v1\\nformula=close[t]-close[t-1]"
    spec = {
        "contract_version": "imi-preregistration-v1",
        "method_id": "alpha-v1",
        "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
        "method_definition": method,
        "invention_id": invention["invention_id"],
        "invention_assessment_id": sandbox_record["assessment_id"],
        "invention_evidence_sha256": sandbox_record["evidence_sha256"],
        "invention_method_binding": {
            "contract_version": "imi-invention-method-binding-v1",
            "invention_id": invention["invention_id"],
            "method_id": "alpha-v1",
            "method_sha256": hashlib.sha256(method.encode()).hexdigest(),
            "relation": "RESEARCH_VARIANT",
            "mapping_statement": "The preregistered method is a bounded research variant of the registered invention; semantic equivalence is not asserted.",
            "mapping_sha256": hashlib.sha256(
                b"The preregistered method is a bounded research variant of the registered invention; semantic equivalence is not asserted."
            ).hexdigest(),
            "limitations": ["Mapping is a declaration and remains pending independent review."],
        },
        "family": "SWING",
        "hypothesis": "Frozen method has positive net expectancy after all costs.",
        "primary_metric": "mean_net_return_bps",
        "alpha": 0.05, "minimum_observations": 100,
        "minimum_independent_clusters": 30, "planned_looks": 1,
        "bootstrap_replicates": 2000, "bootstrap_block_length": 8,
        "bootstrap_seed": 1234, "planned_holding_period_bars": 3,
        "cost_model": {"spread_bps": 0.2, "commission_bps": 0.1,
                       "slippage_bps": 0.2, "swap_bps": 0.1},
        "data_plan": {"provider": "trusted-feed", "license_reference": "license-v1",
                      "dataset_version": "dataset-v1", "snapshot_policy": "immutable"},
        "temporal_split": {"training_window": "expanding", "purge_gap": "3 bars",
                           "oos_window": "chronological", "holdout_policy": "sealed"},
        "multiple_testing": {
            "method": "Holm", "hypothesis_family": "family-v1",
            "family_preregistration_id": family["family_id"],
            "family_preregistration_sha256": family["spec_sha256"],
            "primary_hypothesis_id": "alpha-primary",
        },
    }
    client = TestClient(main.app)
    response = client.post("/api/research/scientific-preregistrations",
                           json={"specification": spec})
    assert response.status_code == 200, response.text

    bad_reference = dict(spec, invention_evidence_sha256="c" * 64)
    rejected = client.post("/api/research/scientific-preregistrations",
                           json={"specification": bad_reference})
    assert rejected.status_code == 422
