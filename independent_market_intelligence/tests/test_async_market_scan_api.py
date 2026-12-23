from __future__ import annotations

import json

from fastapi import BackgroundTasks
import app.main as main


def test_scan_now_queues_background_job_and_returns_without_running_it(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "market_scan_config", lambda: {
        "symbols": ["EURUSD"], "interval_minutes": 60,
    })
    tasks = BackgroundTasks()

    result = main.scan_research_candidates_now(tasks, authorization=None)

    assert result["status"] == "QUEUED"
    assert result["job_id"]
    assert result["signal_emission"] == "DISABLED"
    assert result["trading"] == "DISABLED"
    assert len(tasks.tasks) == 1
    assert tasks.tasks[0].func == main._execute_market_scan_job
    stored = json.loads((tmp_path / "market_scan_job.json").read_text())
    assert stored["job_id"] == result["job_id"]
    assert stored["status"] == "QUEUED"


def test_scan_now_reuses_existing_running_job(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "market_scan_config", lambda: {
        "symbols": ["EURUSD"], "interval_minutes": 60,
    })
    existing = {
        "job_id": "running-job-1", "status": "RUNNING",
        "symbols": ["EURUSD"],
    }
    (tmp_path / "market_scan_job.json").write_text(json.dumps(existing))
    tasks = BackgroundTasks()

    result = main.scan_research_candidates_now(tasks, authorization=None)

    assert result["status"] == "RUNNING"
    assert result["job_id"] == "running-job-1"
    assert tasks.tasks == []


def test_scan_job_status_is_authorized_and_returns_persisted_state(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    stored = {
        "job_id": "finished-job", "status": "COMPLETED",
        "completed_scans": 3, "failed_scans": 1,
        "signal_emission": "DISABLED", "trading": "DISABLED",
    }
    (tmp_path / "market_scan_job.json").write_text(json.dumps(stored))

    result = main.get_research_scan_status("finished-job", authorization=None)

    assert result == stored


def test_background_scan_persists_fail_closed_result(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "run_scheduled_market_scan", lambda registry, symbols: {
        "status": "PARTIAL", "completed_scans": 2, "failed_scans": 1,
        "candidate_capture_status": "PARTIAL",
    })

    main._execute_market_scan_job("job-partial", ["EURUSD"])

    result = json.loads((tmp_path / "market_scan_job.json").read_text())
    assert result["job_id"] == "job-partial"
    assert result["status"] == "PARTIAL"
    assert result["completed_scans"] == 2
    assert result["failed_scans"] == 1
    assert result["signal_emission"] == "DISABLED"
    assert result["trading"] == "DISABLED"
