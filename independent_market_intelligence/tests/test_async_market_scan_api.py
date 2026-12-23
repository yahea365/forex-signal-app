from __future__ import annotations

import json
from datetime import datetime, timezone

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
    assert result["signal_emission"] == "PAPER_ONLY_UNVALIDATED"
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
        "symbols": ["EURUSD"], "started_at": datetime.now(timezone.utc).isoformat(),
        "progress": {"updated_at": datetime.now(timezone.utc).isoformat()},
    }
    (tmp_path / "market_scan_job.json").write_text(json.dumps(existing))
    tasks = BackgroundTasks()

    result = main.scan_research_candidates_now(tasks, authorization=None)

    assert result["status"] == "RUNNING"
    assert result["job_id"] == "running-job-1"
    assert tasks.tasks == []



def test_scan_now_replaces_stale_running_job_with_a_new_job(tmp_path, monkeypatch):
    from datetime import timedelta

    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "market_scan_config", lambda: {
        "symbols": ["EURUSD"], "interval_minutes": 60,
    })
    monkeypatch.setattr(main, "ACTIVE_SCAN_JOB_ID", "stuck-job")
    stale = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
    existing = {
        "job_id": "stuck-job", "status": "RUNNING",
        "symbols": ["EURUSD"], "started_at": stale,
        "progress": {"updated_at": stale},
    }
    (tmp_path / "market_scan_job.json").write_text(json.dumps(existing))
    tasks = BackgroundTasks()

    result = main.scan_research_candidates_now(tasks, authorization=None)

    assert result["status"] == "QUEUED"
    assert result["job_id"] != "stuck-job"
    assert len(tasks.tasks) == 1
    assert main.ACTIVE_SCAN_JOB_ID is None
    stored = json.loads((tmp_path / "market_scan_job.json").read_text())
    assert stored["job_id"] == result["job_id"]
    assert stored["status"] == "QUEUED"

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
    monkeypatch.setattr(main, "run_scheduled_market_scan", lambda registry, symbols, progress_callback=None, signal_store=None: {
        "status": "PARTIAL", "completed_scans": 2, "failed_scans": 1,
        "candidate_capture_status": "PARTIAL", "paper_signal_count": 0,
    })

    main._execute_market_scan_job("job-partial", ["EURUSD"])

    result = json.loads((tmp_path / "market_scan_job.json").read_text())
    assert result["job_id"] == "job-partial"
    assert result["status"] == "PARTIAL"
    assert result["completed_scans"] == 2
    assert result["failed_scans"] == 1
    assert result["signal_emission"] == "PAPER_ONLY_NO_QUALIFIED_SETUP"
    assert result["trading"] == "DISABLED"

def test_interrupted_running_scan_is_recovered_after_process_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    stored = {
        "job_id": "interrupted-job", "status": "RUNNING",
        "symbols": ["EURUSD"], "started_at": "2026-12-23T00:00:00+00:00",
        "signal_emission": "DISABLED", "trading": "DISABLED",
    }
    (tmp_path / "market_scan_job.json").write_text(json.dumps(stored))

    assert main._recover_interrupted_scan_job() is True
    recovered = json.loads((tmp_path / "market_scan_job.json").read_text())
    assert recovered["status"] == "FAILED_CLOSED"
    assert recovered["error_type"] == "PROCESS_RESTART_INTERRUPTED_SCAN"
    assert recovered["signal_emission"] == "DISABLED"
    assert recovered["trading"] == "DISABLED"


def test_terminal_scan_job_is_not_rewritten_by_restart_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    stored = {
        "job_id": "finished-job", "status": "COMPLETED",
        "completed_scans": 4, "failed_scans": 0,
    }
    path = tmp_path / "market_scan_job.json"
    path.write_text(json.dumps(stored))

    assert main._recover_interrupted_scan_job() is False
    assert json.loads(path.read_text()) == stored


def test_scan_status_keeps_job_history_after_latest_pointer_moves(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    first = {"job_id": "first-job", "status": "PARTIAL", "completed_scans": 2}
    second = {"job_id": "second-job", "status": "RUNNING", "completed_scans": 1}

    main._write_scan_job(first, force_latest=True)
    main._write_scan_job(second, force_latest=True)

    assert main.get_research_scan_status("first-job", authorization=None) == first
    assert main.get_research_scan_status("second-job", authorization=None) == second
    latest = json.loads((tmp_path / "market_scan_job.json").read_text())
    assert latest == second

