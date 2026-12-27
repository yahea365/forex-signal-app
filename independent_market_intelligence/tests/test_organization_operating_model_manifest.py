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
    model = manifest["operating_model"]
    security = model["control_units"]["SECURITY_OFFICE"]
    assert security["role_id"] == "IMI-SECURITY-OFFICE-001"
    assert security["independent_of_signal_families"] is True
    assert "DATA_LOSS_PREVENTION_AND_EGRESS_MONITORING" in security["responsibilities"]
    assert "EXECUTE_OR_AUTHORIZE_TRADES" in security["prohibited_authorities"]
    assert any(role["role_id"] == "IMI-SECURITY-OFFICE-001" for role in model["central_roles"])
