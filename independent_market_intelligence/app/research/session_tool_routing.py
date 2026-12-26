"""Evidence-based specialist tool routing by pair, session and news context.

Session boundaries are defined in each market's IANA timezone, so London and
New York daylight-saving changes are handled independently. Holiday status is
only definitive when a versioned market calendar is supplied; absence of a
calendar is explicitly reported and must not be presented as holiday-verified.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MIN_MATURED_TRADES = 30
MIN_WIN_RATE_PCT = 70.0

MARKET_SESSIONS = {
    "ASIA": {"timezone": "Asia/Tokyo", "open": time(9, 0), "close": time(18, 0)},
    "EUROPE": {"timezone": "Europe/London", "open": time(8, 0), "close": time(17, 0)},
    "US": {"timezone": "America/New_York", "open": time(8, 0), "close": time(17, 0)},
}


def _parse_timestamp(timestamp: str, observer_timezone: str = "UTC") -> datetime:
    if not isinstance(timestamp, str) or not timestamp.strip():
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    try:
        value = datetime.fromisoformat(timestamp.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be valid ISO-8601") from exc
    if value.tzinfo is None or value.utcoffset() is None:
        try:
            value = value.replace(tzinfo=ZoneInfo(observer_timezone))
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown observer timezone: {observer_timezone}") from exc
    return value


def build_session_context(
    timestamp: str,
    *,
    observer_timezone: str = "UTC",
    holiday_calendar: dict | None = None,
) -> dict:
    """Return DST-aware FX session context and explicit holiday-calendar confidence.

    holiday_calendar is a versioned mapping keyed by session ID, then ISO local
    date. Values may be "CLOSED", or {"status": "EARLY_CLOSE", "close": "HH:MM"}.
    No public holiday source is assumed or fabricated by this function.
    """
    instant = _parse_timestamp(timestamp, observer_timezone)
    try:
        ZoneInfo(observer_timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"unknown observer timezone: {observer_timezone}") from exc

    active = []
    market_details = {}
    calendar_version = None
    if holiday_calendar is not None:
        if not isinstance(holiday_calendar, dict):
            raise ValueError("holiday_calendar must be an object")
        calendar_version = holiday_calendar.get("version")
        days = holiday_calendar.get("days", {})
        if not isinstance(days, dict):
            raise ValueError("holiday_calendar.days must be an object")
    else:
        days = {}

    for session_id, spec in MARKET_SESSIONS.items():
        local = instant.astimezone(ZoneInfo(spec["timezone"]))
        date_key = local.date().isoformat()
        local_day = local.weekday() < 5
        record = (days.get(session_id, {}) or {}).get(date_key)
        if record == "CLOSED":
            is_open = False
            calendar_status = "CLOSED_BY_CALENDAR"
        else:
            close_time = spec["close"]
            if isinstance(record, dict):
                if record.get("status") == "CLOSED":
                    is_open = False
                    calendar_status = "CLOSED_BY_CALENDAR"
                else:
                    if record.get("status") == "EARLY_CLOSE":
                        try:
                            hh, mm = str(record["close"]).split(":", 1)
                            close_time = time(int(hh), int(mm))
                        except (KeyError, TypeError, ValueError) as exc:
                            raise ValueError(f"invalid early close for {session_id} {date_key}") from exc
                    is_open = local_day and spec["open"] <= local.timetz().replace(tzinfo=None) < close_time
                    calendar_status = "EARLY_CLOSE_APPLIED" if record.get("status") == "EARLY_CLOSE" else "OPEN_BY_SESSION_HOURS"
            else:
                is_open = local_day and spec["open"] <= local.timetz().replace(tzinfo=None) < spec["close"]
                calendar_status = "HOLIDAY_STATUS_UNKNOWN" if holiday_calendar is None else "NO_EXCEPTION_RECORDED"

        if is_open:
            active.append(session_id)
        offset = local.utcoffset()
        market_details[session_id] = {
            "timezone": spec["timezone"],
            "local_time": local.isoformat(),
            "local_date": date_key,
            "utc_offset_minutes": int(offset.total_seconds() // 60) if offset else 0,
            "is_weekday": local_day,
            "is_open_by_session_hours": is_open,
            "calendar_status": calendar_status,
        }

    if len(active) > 1 and "EUROPE" in active and "US" in active:
        session_id = "EUROPE_US_OVERLAP"
    elif active:
        session_id = active[0] if len(active) == 1 else "_".join(active)
    else:
        session_id = "WEEKEND_OR_MARKET_CLOSED"

    return {
        "session_id": session_id,
        "active_sessions": active,
        "timestamp_utc": instant.astimezone(ZoneInfo("UTC")).isoformat(),
        "observer_timezone": observer_timezone,
        "market_sessions": market_details,
        "holiday_calendar_status": "VERIFIED_VERSIONED_CALENDAR" if holiday_calendar is not None and calendar_version else "NOT_CONFIGURED",
        "holiday_calendar_version": calendar_version,
        "holiday_calendar_required_for_definitive_market_open": True,
    }


def _session_for(timestamp: str, timezone_name: str = "UTC") -> str:
    """Compatibility wrapper returning a DST-aware session ID.

    The caller's timezone is used to interpret naive timestamps and is retained
    as observer context; each market's own IANA timezone defines its session.
    """
    return build_session_context(timestamp, observer_timezone=timezone_name)["session_id"]


def build_tool_performance_index(matured_records: list[dict]) -> dict:
    grouped = defaultdict(list)
    for record in matured_records:
        if str(record.get("outcome", "")).upper() not in {"WIN", "LOSS", "BREAKEVEN"}:
            continue
        if not all(record.get(key) for key in ("tool_id", "family", "symbol", "session_id")):
            continue
        if record.get("data_validated") is not True or record.get("costs_validated") is not True:
            continue
        grouped[(record["tool_id"], record["family"], record["symbol"],
                 record["session_id"], record.get("news_id", "NO_NEWS_TAG"))].append(record)
    index = []
    for (tool, family, symbol, session, news), rows in grouped.items():
        decisive = [row for row in rows if str(row["outcome"]).upper() in {"WIN", "LOSS"}]
        wins = sum(str(row["outcome"]).upper() == "WIN" for row in decisive)
        net = sum(float(row.get("net_r", 0) or 0) for row in rows)
        win_rate = 100 * wins / len(decisive) if decisive else None
        index.append({
            "tool_id": tool, "family": family, "symbol": symbol, "session_id": session,
            "news_id": news, "matured_count": len(rows), "decisive_count": len(decisive),
            "win_rate_pct": round(win_rate, 2) if win_rate is not None else None,
            "net_r": round(net, 4),
            "eligible_for_specialist_routing": len(decisive) >= MIN_MATURED_TRADES
                and win_rate is not None and win_rate >= MIN_WIN_RATE_PCT and net > 0,
        })
    return {
        "index_type": "IMI_TOOL_CONTEXT_PERFORMANCE",
        "records": index,
        "minimum_matured_decisive_trades": MIN_MATURED_TRADES,
        "promotion_requires_valid_data_costs_and_positive_net_expectancy": True,
    }


def recommend_tools(*, index: dict, symbol: str, family: str, session_id: str,
                    news_id: str | None = None) -> dict:
    rows = index.get("records", [])
    exact = [row for row in rows if row.get("symbol") == symbol
             and row.get("family") == family and row.get("session_id") == session_id
             and row.get("eligible_for_specialist_routing")]
    if news_id:
        exact_news = [row for row in exact if row.get("news_id") == news_id]
        if exact_news:
            exact = exact_news
    exact.sort(key=lambda row: (row.get("win_rate_pct") or 0, row.get("net_r") or 0,
                               row.get("decisive_count") or 0), reverse=True)
    return {
        "symbol": symbol, "family": family, "session_id": session_id, "news_id": news_id,
        "recommended_tools": [{
            "tool_id": row["tool_id"], "win_rate_pct": row["win_rate_pct"],
            "matured_count": row["matured_count"], "net_r": row["net_r"],
            "matched_news_id": row["news_id"],
        } for row in exact],
        "routing_status": "SPECIALIST_TOOLS_AVAILABLE" if exact else "NO_CONTEXT_MATCH_USE_FAMILY_BASELINE",
        "must_not_treat_unverified_or_sparse_tools_as_high_score": True,
    }
