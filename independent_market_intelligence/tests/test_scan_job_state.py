from datetime import datetime, timedelta, timezone

from app.research.scan_job_state import expire_stale_scan_job


def test_fresh_running_scan_is_not_expired():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    job = {
        "status": "RUNNING",
        "started_at": (now - timedelta(minutes=20)).isoformat(),
        "progress": {"updated_at": (now - timedelta(seconds=30)).isoformat()},
    }
    assert expire_stale_scan_job(job, now=now) is False
    assert job["status"] == "RUNNING"


def test_stale_running_scan_is_failed_closed_and_recoverable():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    job = {
        "job_id": "old-job",
        "status": "RUNNING",
        "started_at": (now - timedelta(minutes=20)).isoformat(),
        "progress": {"updated_at": (now - timedelta(minutes=11)).isoformat()},
    }
    assert expire_stale_scan_job(job, now=now) is True
    assert job["status"] == "FAILED_CLOSED"
    assert job["error_type"] == "STALE_SCAN_RECOVERED"
    assert job["signal_emission"] == "DISABLED"
    assert job["trading"] == "DISABLED"
    assert job["job_id"] == "old-job"


def test_stale_queued_scan_is_recovered_but_recent_queue_is_preserved():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    recent = {"status": "QUEUED", "queued_at": (now - timedelta(seconds=30)).isoformat()}
    stale = {"status": "QUEUED", "queued_at": (now - timedelta(minutes=4)).isoformat()}
    assert expire_stale_scan_job(recent, now=now) is False
    assert expire_stale_scan_job(stale, now=now) is True
    assert stale["status"] == "FAILED_CLOSED"


def test_running_scan_without_valid_heartbeat_fails_closed():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    job = {"status": "RUNNING", "started_at": "not-a-timestamp"}
    assert expire_stale_scan_job(job, now=now) is True
    assert job["error_type"] == "STALE_SCAN_RECOVERED"
