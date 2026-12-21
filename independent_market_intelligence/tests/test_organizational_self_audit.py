from app.research.organizational import canonical_sha256
from app.research.organizational_self_audit import (
    OrganizationSelfAuditRegistry,
    audit_family_report,
)


def _report():
    return {
        "family": "SCALP",
        "manager_id": "FAMILY-MANAGER-SCALP-001",
        "manager_authority": "FAMILY_REVIEW_AND_REPORT_ONLY",
        "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "snapshot": {
            "snapshot_id": "snap-1",
            "snapshot_sha256": "a" * 64,
            "hash_scope": "FULL_OHLC_SNAPSHOT",
        },
        "candidate": {"direction": "BUY", "reference_price": 1.08},
        "manager_status": "REVIEW_COMPLETE",
        "scanner_review": {
            "suite_status": "COMPLETED",
            "scanner_payload_integrity": "VERIFIED",
            "deadline_status": "BOUNDED",
        },
        "gate_result": {"approved": True},
        "risk_exit_review": {
            "family": "SCALP",
            "status": "RESEARCH_PLAN_AVAILABLE",
            "policy_validation": "SCIENTIFICALLY_APPROVED",
        },
        "specialist_dissent": [],
    }


def test_self_audit_flags_unvalidated_science_and_never_invents_quality_score():
    report = _report()
    report["gate_result"] = {"approved": False}
    report["risk_exit_review"]["policy_validation"] = "UNVALIDATED_RESEARCH_POLICY"
    audit = audit_family_report(report)
    codes = {item["code"] for item in audit["findings"]}
    assert "SCIENTIFIC_GATES_NOT_APPROVED" in codes
    assert "RISK_EXIT_POLICY_NOT_VALIDATED" in codes
    assert audit["status"] == "NOT_READY_BLOCKING_FINDINGS"
    assert audit["quality_score"] is None
    assert audit["predictive_accuracy_assessed"] is False
    assert audit["scientific_validity_claimed"] is False
    assert audit["signal_emission"] == "DISABLED"
    assert audit["trading"] == "DISABLED"


def test_self_audit_accepts_only_structural_process_checks_not_predictive_claims():
    audit = audit_family_report(_report())
    assert audit["status"] == "PROCESS_CHECKS_PASSED_SCIENTIFIC_VALIDITY_STILL_REQUIRES_OOS"
    assert audit["blocking_findings"] == 0
    assert audit["quality_score"] is None
    assert audit["promotion"] == "FORBIDDEN"


def test_self_audit_fails_closed_on_manager_identity_or_snapshot_provenance():
    report = _report()
    report["manager_id"] = "OTHER"
    report["snapshot"]["snapshot_sha256"] = None
    audit = audit_family_report(report)
    codes = {item["code"] for item in audit["findings"]}
    assert "MANAGER_IDENTITY_MISMATCH" in codes
    assert "SNAPSHOT_PROVENANCE_INCOMPLETE" in codes


def test_self_audit_receipts_are_append_only_and_idempotent(tmp_path):
    audit = audit_family_report(_report())
    registry = OrganizationSelfAuditRegistry(str(tmp_path / "audits.sqlite3"))
    first = registry.append(audit)
    replay = registry.append(audit)
    assert first["audit_id"] == replay["audit_id"]
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    listed = registry.list()
    assert len(listed) == 1
    assert listed[0]["audit_sha256"] == audit["audit_sha256"]


def test_self_audit_registry_rejects_tampered_receipt(tmp_path):
    audit = audit_family_report(_report())
    audit["status"] = "FAKE_APPROVED"
    registry = OrganizationSelfAuditRegistry(str(tmp_path / "audits.sqlite3"))
    try:
        registry.append(audit)
    except ValueError as exc:
        assert "digest mismatch" in str(exc)
    else:
        raise AssertionError("tampered audit receipt was accepted")

def test_self_audit_registry_rejects_recomputed_digest_with_forged_identity(tmp_path):
    audit = audit_family_report(_report())
    audit["audit_id"] = "IMI-AUDIT-" + "F" * 20
    audit["audit_sha256"] = canonical_sha256({
        key: value for key, value in audit.items() if key != "audit_sha256"
    })
    registry = OrganizationSelfAuditRegistry(str(tmp_path / "forged-audits.sqlite3"))
    try:
        registry.append(audit)
    except ValueError as exc:
        assert "identity mismatch" in str(exc)
    else:
        raise AssertionError("forged audit identity was accepted")
