from __future__ import annotations

import sqlite3
import pytest

from app.research.nightly_executive_registry import NightlyExecutiveReportRegistry


def _report():
    return {
        "run_id": "nightly-test-001",
        "mode": "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT",
        "started_at": "2026-12-21T20:30:00+00:00",
        "finished_at": "2026-12-21T20:31:00+00:00",
        "stage_status": "PARTIAL",
        "failed_stages": [],
        "skipped_stages": ["MARKET_DATA_EVALUATION"],
        "stages": [{"stage": "MARKET_DATA_EVALUATION", "status": "SKIPPED"}],
        "promotion": "DISABLED",
        "trading": "DISABLED",
    }


def test_nightly_executive_report_is_append_only_and_replayable(tmp_path):
    registry = NightlyExecutiveReportRegistry(str(tmp_path / "nightly.sqlite3"))
    report = _report()
    first = registry.append(report)
    replay = registry.append(report)
    assert first["report_id"] == replay["report_id"]
    assert first["report_sha256"] == replay["report_sha256"]
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    listed = registry.list()
    assert len(listed) == 1
    assert listed[0]["run_id"] == report["run_id"]
    assert listed[0]["report_sha256"] == first["report_sha256"]


def test_nightly_executive_report_rejects_non_nightly_payload(tmp_path):
    registry = NightlyExecutiveReportRegistry(str(tmp_path / "nightly.sqlite3"))
    with pytest.raises(ValueError):
        registry.append({"mode": "NOT_A_NIGHTLY_REPORT"})


def test_nightly_executive_report_ledger_blocks_mutation(tmp_path):
    path = tmp_path / "nightly.sqlite3"
    registry = NightlyExecutiveReportRegistry(str(path))
    registry.append(_report())
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM nightly_executive_reports")
