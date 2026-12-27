from app.research.organizational import FAMILIES, build_organization_manifest


def test_organization_manifest_enforces_chief_final_signature_and_family_manager_chain():
    manifest = build_organization_manifest()
    model = manifest["operating_model"]
    chief = model["chief_executive"]
    assert chief["role_id"] == "CHIEF-DECISION-ENGINEER-001"
    assert chief["signature_required_for_official_output"] is True
    assert chief["can_bypass_evidence_and_scientific_gates"] is False
    assert model["family_workflow"][-1] == (
        "ONLY_CHIEF_APPROVED_PACKET_MAY_ENTER_ORGANIZATION_APPROVED_OUTPUT_LEDGER"
    )
    for family in FAMILIES:
        item = manifest["families"][family]
        assert item["corporate_color"].startswith("#")
        assert item["manager"]["authority"] == "FAMILY_REVIEW_AND_REPORT_ONLY"
        assert item["risk_exit_unit"]["unit_id"]
        assert item["specialists"]
        assert item["cross_family_parameter_borrowing"] == "FORBIDDEN"


def test_ai_family_is_direct_chief_candidate_path_and_not_fake_connected():
    manifest = build_organization_manifest()
    model = manifest["operating_model"]
    assert "AI_CANDIDATES_ROUTE_DIRECTLY_TO_CHIEF_WITH_MODEL_PROMPT_DATA_AND_COST_LINEAGE" in model["ai_workflow"]
    ai = manifest["families"]["INDEPENDENT_AI"]
    assert ai["provider_status"] == "NOT_CONNECTED_UNLESS_OPERATOR_ALLOWLIST_AND_SMOKE_TEST"
    assert ai["signal_emission"] == "DISABLED"


def test_scanner_and_tool_specialization_require_traceability_and_abstention():
    manifest = build_organization_manifest()
    model = manifest["operating_model"]
    scanner = model["scanner_operation"]
    assert scanner["current_scanner_count"] == len(scanner["current_scanners"])
    assert scanner["scanner_vote_or_signature_authority"] == "NONE"
    assert scanner["missing_or_stale_evidence_action"] == "ABSTAIN_AND_LOG_GAP"
    scheduling = model["tool_contextual_scheduling"]
    assert "SYMBOL" in scheduling["scope_dimensions"]
    assert "SESSION_ID" in scheduling["scope_dimensions"]
    assert "NEWS_EVENT_ID" in scheduling["scope_dimensions"]
    assert scheduling["context_mismatch_forbids_performance_borrowing"] is True


def test_nightly_and_weekly_offices_report_to_chief_and_disclose_real_metrics():
    manifest = build_organization_manifest()
    offices = manifest["operating_model"]["evaluation_offices"]
    assert offices["nightly_audit_local_time"] == "22:30"
    assert offices["nightly_report_to_chief"] is True
    assert offices["weekly_report_to_chief"] is True
    assert offices["metrics_must_disclose_sample_size_costs_and_OOS_status"] is True


def test_manifest_includes_independent_security_office_control_unit():
    manifest = build_organization_manifest()
    security = manifest["control_units"]["SECURITY_OFFICE"]
    assert security["role_id"] == "IMI-SECURITY-OFFICE-001"
    assert security["independent_of_signal_families"] is True
    assert "DATA_LOSS_PREVENTION_AND_EGRESS_MONITORING" in security["responsibilities"]
    assert "EXECUTE_OR_AUTHORIZE_TRADES" in security["prohibited_authorities"]
    assert any(role["role_id"] == "IMI-SECURITY-OFFICE-001" for role in manifest["central_roles"])


def test_ai_role_counts_are_not_misreported_as_connected_models_or_costs():
    from app.research.organizational import INDEPENDENT_AI_FAMILY_ROLES, build_family_team_manifest
    manifest = build_organization_manifest()
    ai = manifest["families"]["INDEPENDENT_AI"]
    assert ai["specialist_role_count"] == len(INDEPENDENT_AI_FAMILY_ROLES)
    assert ai["verified_model_instance_count"] == 0
    assert ai["model_instance_count_status"] == "NOT_VERIFIED"
    assert ai["external_model_cost_status"] == "NOT_CONFIGURED"
    team = build_family_team_manifest("INDEPENDENT_AI", {"provider-a", "provider-b"})
    assert team["specialist_role_count"] == len(INDEPENDENT_AI_FAMILY_ROLES)
    assert team["configured_provider_id_count"] == 2
    assert team["verified_model_instance_count"] == 0
    assert team["external_model_cost_usd"] is None


def test_organization_manifest_reports_allowlisted_ollama_as_configured_not_verified(monkeypatch):
    monkeypatch.setenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "OLLAMA")
    monkeypatch.setenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "OLLAMA")
    manifest = build_organization_manifest()
    ai = manifest["families"]["INDEPENDENT_AI"]
    assert ai["configured_provider_ids"] == ["OLLAMA"]
    assert ai["configured_provider_id_count"] == 1
    assert ai["verified_model_instance_count"] == 0
    assert ai["model_instance_count_status"] == "CONFIGURED_NOT_RUNTIME_VERIFIED"
    assert ai["provider_status"] == "ALLOWLIST_CONFIGURED_CONNECTION_UNVERIFIED"
    assert ai["provider_compute_cost_status"] == "LOCAL_RESOURCE_COST_UNMONETIZED"
    assert manifest["implementation_status"]["local_qwen"] == "CONFIGURED_NOT_RUNTIME_VERIFIED"
    from app.research.organizational import build_family_team_manifest
    team = build_family_team_manifest("INDEPENDENT_AI")
    assert team["configured_provider_ids"] == ["OLLAMA"]
    assert team["configured_provider_id_count"] == 1
    assert team["verified_model_instance_count"] == 0
