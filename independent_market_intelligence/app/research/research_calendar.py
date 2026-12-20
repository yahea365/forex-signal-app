"""Operational calendar for the research inventor.

Market observation, evidence evaluation and nightly audits continue during
holidays. Only hypothesis invention is paused on configured research holidays.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo


DEFAULT_PAUSE_DATES = {(12, 24), (12, 25), (12, 26), (1, 1)}


def inventor_status(now: datetime | None = None, timezone_name: str = "Europe/Berlin",
                    env: dict[str, str] | None = None) -> dict:
    source = os.environ if env is None else env
    zone = ZoneInfo(timezone_name)
    instant = now or datetime.now(zone)
    if instant.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = instant.astimezone(zone)
    forced_pause = source.get("IMI_INVENTOR_PAUSED", "").strip().lower() in {"1", "true", "yes"}
    forced_enabled = source.get("IMI_INVENTOR_FORCE_ENABLED", "").strip().lower() in {"1", "true", "yes"}
    if forced_pause:
        enabled, reason = False, "OPERATOR_PAUSE"
    elif (local.month, local.day) in DEFAULT_PAUSE_DATES:
        # Holiday shutdown is a hard policy: ordinary force-enable overrides
        # cannot restart the inventor during the Christmas/New Year pause.
        enabled, reason = False, "RESEARCH_HOLIDAY_PAUSE"
    elif forced_enabled:
        enabled, reason = True, "OPERATOR_OVERRIDE"
    else:
        enabled, reason = True, "SCHEDULED_RESEARCH_DAY"
    return {
        "inventor_enabled": enabled,
        "reason": reason,
        "local_date": local.date().isoformat(),
        "timezone": timezone_name,
        "holiday_policy": "HARD_PAUSE_INVENTION_ONLY; FORCE_ENABLED_CANNOT_OVERRIDE; MARKET_OBSERVATION_AND_EVALUATION_CONTINUE",
        "manual_pause_env": "IMI_INVENTOR_PAUSED",
        "manual_override_env": "IMI_INVENTOR_FORCE_ENABLED",
    }
