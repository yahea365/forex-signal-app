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
    assert result["signal_emission"] == "NO_QUALIFIED_LIVE_SIGNAL"
    assert result["live_data_signal_count"] == 0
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
    monkeypatch.setattr(main, "run_scheduled_market_scan", lambda registry, symbols, progress_callback=None, signal_store=None: {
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

def test_scan_now_accepts_only_a_subset_of_approved_runtime_symbols(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "market_scan_config", lambda: {
        "symbols": ["EURUSD", "GBPUSD", "USDJPY"], "interval_minutes": 60,
    })
    tasks = BackgroundTasks()

    result = main.scan_research_candidates_now(tasks, symbols="EURUSD", authorization=None)

    assert result["status"] == "QUEUED"
    assert result["symbols"] == ["EURUSD"]
    assert tasks.tasks[0].args == (result["job_id"], ["EURUSD"])


def test_scan_now_rejects_symbols_outside_approved_runtime_allowlist(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException

    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "market_scan_config", lambda: {
        "symbols": ["EURUSD", "GBPUSD", "USDJPY"], "interval_minutes": 60,
    })

    with pytest.raises(HTTPException) as error:
        main.scan_research_candidates_now(BackgroundTasks(), symbols="AUDUSD", authorization=None)

    assert error.value.status_code == 422

def test_scan_now_rejects_oversized_symbols_parameter(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException

    monkeypatch.setattr(main, "ENV", "development")
    monkeypatch.setattr(main, "API_TOKEN", "")
    monkeypatch.setattr(main, "SCAN_JOB_PATH", tmp_path / "market_scan_job.json")
    monkeypatch.setattr(main, "market_scan_config", lambda: {
        "symbols": ["EURUSD", "GBPUSD", "USDJPY"], "interval_minutes": 60,
    })

    with pytest.raises(HTTPException) as error:
        main.scan_research_candidates_now(BackgroundTasks(), symbols="A" * 161, authorization=None)

    assert error.value.status_code == 422
