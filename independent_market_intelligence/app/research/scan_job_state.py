"""Durable scan-job liveness and stale-job recovery helpers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

RUNNING_SCAN_STALE_AFTER = timedelta(minutes=10)
QUEUED_SCAN_STALE_AFTER = timedelta(minutes=3)


def expire_stale_scan_job(job: dict[str, Any], *, now: datetime | None = None) -> bool:
    """Fail closed when a process-local scan no longer updates its durable heartbeat.

    FastAPI BackgroundTasks cannot resume after a worker crash or a permanently
    blocked call. Without this guard, the persisted RUNNING marker can prevent
    every future scan request from starting. Provider calls and specialist stages
    are bounded, so ten minutes without a heartbeat is treated as abandoned.
    """
    if not isinstance(job, dict):
        return False
    status = str(job.get("status", "")).upper()
    if status not in {"QUEUED", "RUNNING"}:
        return False

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
    raw_timestamp = (
        progress.get("updated_at") or job.get("started_at") or job.get("queued_at")
        if status == "RUNNING"
        else job.get("queued_at")
    )
    try:
        heartbeat = datetime.fromisoformat(str(raw_timestamp).replace("Z", "+00:00"))
        if heartbeat.tzinfo is None or heartbeat.utcoffset() is None:
            raise ValueError("scan heartbeat must include a timezone")
        age = current_time.astimezone(timezone.utc) - heartbeat.astimezone(timezone.utc)
    except (TypeError, ValueError):
        # A queued/running marker without a trustworthy timestamp cannot be
        # proven active; recover it rather than locking the scan endpoint forever.
        age = RUNNING_SCAN_STALE_AFTER + timedelta(seconds=1)

    threshold = QUEUED_SCAN_STALE_AFTER if status == "QUEUED" else RUNNING_SCAN_STALE_AFTER
    if age <= threshold:
        return False

    job.update({
        "status": "FAILED_CLOSED",
        "completed_at": current_time.astimezone(timezone.utc).isoformat(),
        "error_type": "STALE_SCAN_RECOVERED",
        "recovery_reason": f"{status} scan stopped updating its heartbeat for more than {int(threshold.total_seconds())} seconds",
        "signal_emission": "DISABLED",
        "trading": "DISABLED",
    })
    return True
