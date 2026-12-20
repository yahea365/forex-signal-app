import json

from fastapi.testclient import TestClient

import app.main as main


def test_audit_history_returns_only_persisted_nightly_and_daily_reports(monkeypatch, tmp_path):
    audit_dir = tmp_path / "audits"
    audit_dir.mkdir()
    (audit_dir / "nightly_research_report.json").write_text(json.dumps({
        "run_id": "night-run-1",
        "mode": "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT",
        "stage_status": "PARTIAL",
        "started_at": "2026-12-20T21:30:00+00:00",
        "finished_at": "2026-12-20T21:31:00+00:00",
        "stages": [],
    }), encoding="utf-8")
    (audit_dir / "nightly_20261220T213000Z_night-run-1.json").write_text(json.dumps({
        "run_id": "night-run-1",
        "mode": "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT",
        "stage_status": "PARTIAL",
        "started_at": "2026-12-20T21:30:00+00:00",
        "finished_at": "2026-12-20T21:31:00+00:00",
        "stages": [],
    }), encoding="utf-8")
    (audit_dir / "2026-12-20.json").write_text(json.dumps({
        "audit_date": "2026-12-20",
        "generated_at": "2026-12-20T21:32:00+00:00",
        "signals_reviewed": 0,
    }), encoding="utf-8")
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")

    response = TestClient(main.app).get("/api/audit/history?limit=10")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["audit_generation_triggered"] is False
    assert payload["available_reports"] == 2
    assert {item["report_type"] for item in payload["items"]} == {
        "NIGHTLY_RESEARCH_AND_MODEL_HEALTH_AUDIT",
        "DAILY_SIGNAL_OUTCOME_AUDIT",
    }


def test_audit_history_returns_empty_when_no_reports_exist(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    response = TestClient(main.app).get("/api/audit/history")
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_dashboard_exposes_three_project_pages_and_colored_signal_levels():
    html = TestClient(main.app).get("/").text
    assert 'id="page-project"' in html
    assert 'id="page-history"' in html
    assert 'id="page-reports"' in html
    assert 'id="projectTimeline"' in html
    assert 'id="nightlyReports"' in html
    assert 'id="weeklyReports"' in html
    assert 'class="price-box entry"' in html
    assert 'class="price-box stop"' in html
    assert 'class="price-box target targets"' in html
