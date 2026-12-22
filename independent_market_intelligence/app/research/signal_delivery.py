"""Opt-in Telegram delivery for clearly labeled research candidates; never trade signals."""
from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

import httpx


class ResearchAlertNotConfigured(RuntimeError):
    pass


def telegram_config(env: Mapping[str, str] | None = None) -> tuple[str, str] | None:
    source = os.environ if env is None else env
    enabled = source.get("IMI_RESEARCH_ALERTS_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
    if not enabled:
        return None
    token = source.get("IMI_TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = source.get("IMI_TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise ResearchAlertNotConfigured("Telegram research alerting requires bot token and chat ID")
    if len(token) < 20 or len(token) > 256 or any(char.isspace() for char in token):
        raise ResearchAlertNotConfigured("Telegram bot token format is invalid")
    if len(chat_id) > 128:
        raise ResearchAlertNotConfigured("Telegram chat ID is too long")
    return token, chat_id


def send_research_candidate(candidate: dict[str, Any], *, env: Mapping[str, str] | None = None,
                            client: httpx.Client | None = None) -> dict[str, Any]:
    config = telegram_config(env)
    if config is None:
        return {"status": "DISABLED_BY_DEFAULT"}
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be an object")
    direction = str(candidate.get("candidate_direction", "WAIT")).upper()
    if direction not in {"BUY", "SELL"}:
        return {"status": "SKIPPED_NO_DIRECTIONAL_CANDIDATE"}
    symbol = str(candidate.get("symbol", "")).upper()
    family = str(candidate.get("family", "")).upper()
    timeframe = str(candidate.get("timeframe", "")).upper()
    snapshot_id = str(candidate.get("snapshot_id", ""))
    if not symbol or not family or not timeframe or not snapshot_id:
        raise ValueError("research candidate requires symbol, family, timeframe and snapshot ID")
    score = candidate.get("diagnostic_priority_score")
    score_text = f"{float(score):.3f}" if isinstance(score, (int, float)) and not isinstance(score, bool) else "unavailable"
    text = (
        "IMI RESEARCH CANDIDATE — NOT A TRADING SIGNAL\n"
        f"Instrument: {symbol}\nHorizon family: {family}\nTimeframe: {timeframe}\n"
        f"Candidate direction: {direction}\nDiagnostic priority (not probability): {score_text}\n"
        f"Snapshot: {snapshot_id}\n"
        "Research-only output. No scientific approval, calibrated probability, order or execution."
    )
    token, chat_id = config
    owned = client is None
    http = client or httpx.Client(timeout=10.0, follow_redirects=False)
    try:
        response = http.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        )
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict) or body.get("ok") is not True:
            raise RuntimeError("Telegram API did not confirm alert delivery")
        return {"status": "DELIVERED_RESEARCH_ALERT", "message_id": body.get("result", {}).get("message_id")}
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        # Never include the request URL or token in persisted error details.
        return {"status": "DELIVERY_FAILED", "error_type": type(exc).__name__}
    finally:
        if owned:
            http.close()
