from app.research.organizational import CENTRAL_ROLES, build_organization_manifest


def test_security_office_is_cross_organizational_and_can_block_unsafe_egress():
    manifest = build_organization_manifest()
    office = manifest["security_office"]
    assert office["role_id"] == "SECURITY-INFORMATION-PROTECTION-OFFICE-001"
    assert office["reports_to"] == ["CHIEF-DECISION-ENGINEER-001", "PROJECT_OWNER"]
    assert office["default_external_ai_policy"] == "DENY_UNLESS_ALLOWLISTED_SANITIZED_AND_APPROVED"
    assert office["fail_mode"] == "CLOSED"
    assert office["can_block_unsafe_transfer"] is True
    assert office["can_approve_signals_or_modify_trading_logic"] is False
    role = next(item for item in CENTRAL_ROLES if item["role_id"] == office["role_id"])
    assert role["scope"] == "CROSS_ORGANIZATION"


def test_external_quality_reviewer_is_advisory_and_not_connected_by_default():
    manifest = build_organization_manifest()
    reviewer = manifest["external_ai_quality_review"]
    assert reviewer["provider_candidate"] == "GROQ"
    assert reviewer["provider_status"] == "CANDIDATE_NOT_CONNECTED_NOT_APPROVED"
    assert reviewer["input"] == "SECURITY_GATE_APPROVED_SANITIZED_AGGREGATED_REPORTS_ONLY"
    assert reviewer["must_not_interfere_with_qwen_audit"] is True
    assert "NO_CODE_ACCESS" in reviewer["authority"]
    assert "NO_VOTE" in reviewer["authority"]
    assert "NO_SIGNAL_OR_TRADE_AUTHORITY" in reviewer["authority"]
