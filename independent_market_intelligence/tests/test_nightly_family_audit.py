from datetime import datetime, timezone

from app.audit.daily import build_daily_audit


class FakeSignals:
    def list(self, limit=500):
        rows = []
        for family in ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"):
            rows.extend([
                {"family": family, "status": "HIT_TP", "created_at": "2026-12-20T10:00:00Z", "tool_id": "trend-tool"},
                {"family": family, "status": "HIT_TP", "created_at": "2026-12-20T11:00:00Z", "tool_id": "trend-tool"},
                {"family": family, "status": "HIT_SL", "created_at": "2026-12-20T12:00:00Z", "tool_id": "turn-tool"},
                {"family": family, "status": "ACTIVE", "created_at": "2026-12-20T13:00:00Z", "tool_id": None},
            ])
        return rows


class FakeExperiments:
    def list(self, limit=500):
        return []


class FakeToolEvidence:
    def list(self, limit=500):
        return [{
            "evidence_id": "evidence-1",
            "recorded_at": "2026-12-20T15:00:00+00:00",
            "evidence": {"tool": "new-diagnostic-tool", "family": "SCALP"},
            "source_trust": "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED",
            "promotion": "FORBIDDEN",
        }]


class FakeInventions:
    def list(self, limit=500):
        return [{
            "invention_id": "sha256-id",
            "created_at": "2026-12-20T15:01:00+00:00",
            "family": "SWING",
            "grammar_version": "v1",
            "specification": {"name": "new wave hypothesis"},
        }]


def test_daily_audit_reports_per_family_score_wins_losses_and_tool_inventory(tmp_path):
    report = build_daily_audit(
        FakeSignals(),
        now=datetime(2026, 12, 20, 16, 0, tzinfo=timezone.utc),
        output_dir=tmp_path,
        experiment_store=FakeExperiments(),
        tool_evidence_registry=FakeToolEvidence(),
        invention_registry=FakeInventions(),
    )

    assert report["scheduled_local_time"] == "22:30"
    assert report["timezone"] == "Europe/Berlin"
    for family in ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"):
        item = report["per_family"][family]
        assert item["total"] == 4
        assert item["profitable_signals"] == 2
        assert item["losing_signals"] == 1
        assert item["pending_signals"] == 1
        assert item["score_0_100"] == 66.67
        assert item["sample_quality"] == "MINIMUM_SAMPLE_NOT_MET"
        assert set(item["tools_used"]) == {"trend-tool", "turn-tool", "BASELINE_ONLY"}

    inventory = report["tool_inventory"]
    assert inventory["registered_tool_evidence_count"] == 1
    assert inventory["new_tool_evidence_today"][0]["tool"] == "new-diagnostic-tool"
    assert inventory["new_research_inventions_today"][0]["name"] == "new wave hypothesis"
    assert inventory["new_research_inventions_today"][0]["status"] == "REGISTERED_RESEARCH_PROPOSAL_NOT_IMPLEMENTED_TOOL"
    saved = __import__("json").loads((tmp_path / "2026-12-20.json").read_text())
    assert saved["tool_inventory"]["registered_tool_evidence_count"] == 1
