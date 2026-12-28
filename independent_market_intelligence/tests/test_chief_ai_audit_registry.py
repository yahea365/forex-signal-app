from app.research.chief_ai_audit_registry import ChiefAIAuditReportRegistry


def _payload():
    return {
        "source": "QWEN_OLLAMA",
        "model": "qwen2.5-coder:3b",
        "runtime": "OLLAMA_LOCAL",
        "audited_commit": "a" * 40,
        "report_sha256": "b" * 64,
        "report_ref": "https://github.com/yahea365/forex-signal-app/actions/runs/123",
        "summary": "Source-level audit completed. Critical findings require Chief review.",
        "status": "COMPLETED",
        "scope": "IMI_ONLY",
        "severity_counts": {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 0},
        "severity_counts_status": "COMPUTED",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
        "code_changes": "NONE",
        "chief_review_required": True,
    }


def test_chief_ai_audit_registry_is_append_only_and_idempotent(tmp_path):
    registry = ChiefAIAuditReportRegistry(str(tmp_path / "chief-ai-audits.sqlite3"))
    first = registry.append(_payload())
    replay = registry.append(_payload())
    assert first["report_id"] == replay["report_id"]
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    listed = registry.list()
    assert len(listed) == 1
    assert listed[0]["source"] == "QWEN_OLLAMA"
    assert listed[0]["review_status"] == "PENDING_CHIEF_REVIEW"
    assert listed[0]["recorded_at"]
    assert listed[0]["signal_emission"] == "DISABLED"
    assert listed[0]["trading"] == "DISABLED"


def test_chief_ai_audit_registry_rejects_signal_publication_or_trading(tmp_path):
    registry = ChiefAIAuditReportRegistry(str(tmp_path / "chief-ai-audits.sqlite3"))
    payload = _payload()
    payload["trading"] = "ENABLED"
    try:
        registry.append(payload)
    except ValueError as exc:
        assert "cannot enable trading" in str(exc)
    else:
        raise AssertionError("AI audit report must not enable trading")


def test_chief_ai_audit_registry_rejects_non_imi_scope_and_code_changes(tmp_path):
    registry = ChiefAIAuditReportRegistry(str(tmp_path / "chief-ai-audits.sqlite3"))
    payload = _payload()
    payload["scope"] = "WHOLE_REPOSITORY"
    try:
        registry.append(payload)
    except ValueError as exc:
        assert "IMI_ONLY" in str(exc)
    else:
        raise AssertionError("non-IMI scope must be rejected")
    payload = _payload()
    payload["code_changes"] = "MODIFIED"
    try:
        registry.append(payload)
    except ValueError as exc:
        assert "read-only" in str(exc)
    else:
        raise AssertionError("mutating audit must be rejected")


def test_chief_ai_audit_registry_rejects_tampered_persisted_payload(tmp_path):
    import sqlite3

    path = tmp_path / "chief-ai-audits.sqlite3"
    registry = ChiefAIAuditReportRegistry(str(path))
    registry.append(_payload())
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER chief_ai_audit_no_update")
        row = db.execute("SELECT report_id, report_json FROM chief_ai_audit_reports").fetchone()
        db.execute("UPDATE chief_ai_audit_reports SET report_json=? WHERE report_id=?",
                   (row[1].replace("COMPLETED", "PARTIAL"), row[0]))
    try:
        registry.list()
    except RuntimeError as exc:
        assert "integrity" in str(exc)
    else:
        raise AssertionError("tampered audit payload must fail integrity validation")



def test_chief_ai_audit_registry_keeps_qwen_and_external_adviser_runtimes_separate(tmp_path):
    registry = ChiefAIAuditReportRegistry(str(tmp_path / "chief-ai-audits.sqlite3"))
    payload = _payload()
    payload["runtime"] = "EXTERNAL_PROVIDER"
    try:
        registry.append(payload)
    except ValueError as exc:
        assert "local Ollama" in str(exc)
    else:
        raise AssertionError("Qwen audit must not be recorded as an external provider")
