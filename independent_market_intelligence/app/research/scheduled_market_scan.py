"""Configured, research-only market polling for the four core IMI horizons.

Polling is disabled by default. It requires the separately licensed provider
adapter and explicit symbols. It stores verified snapshots and diagnostic
candidate packets only; no signals or orders are emitted.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.data.contracts import MarketSnapshot
from app.data.provider_client import fetch_provider_snapshot
from app.data.snapshot_registry import SnapshotRegistry
from app.research.opportunity_intelligence import discover_opportunities
from app.research.family_contract import FAMILY_TIMEFRAMES
from app.research.scanner_suite import run_specialist_scanners
from app.research.outcome_api import register_discovery_candidates
from app.research.signal_delivery import send_research_candidate
from app.research.technical_signal_engine import build_technical_signal
from app.research.live_signal_emitter import emit_live_data_signal
from app.data.market_calendar_provider import fetch_market_calendar_evidence
from app.data.biquote_live import fetch_biquote_live_quotes, LIVE_SYMBOLS

_SYMBOL = re.compile(r"^[A-Z]{6}$")


class MarketScanConfigurationError(ValueError):
    """Invalid or unsafe scheduled scan configuration."""


def market_scan_config(env: dict[str, str] | None = None) -> dict[str, Any] | None:
    env = os.environ if env is None else env
    enabled = env.get("IMI_MARKET_SCAN_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
    if not enabled:
        return None
    symbols = [item.strip().upper() for item in env.get("IMI_MARKET_SCAN_SYMBOLS", "").split(",") if item.strip()]
    if not symbols or len(symbols) > 20 or len(set(symbols)) != len(symbols):
        raise MarketScanConfigurationError("IMI_MARKET_SCAN_SYMBOLS must contain 1-20 unique currency pairs")
    if any(not _SYMBOL.fullmatch(item) for item in symbols):
        raise MarketScanConfigurationError("market scan symbols must be six-letter currency pairs")
    try:
        interval = int(env.get("IMI_MARKET_SCAN_INTERVAL_MINUTES", "15"))
    except ValueError as exc:
        raise MarketScanConfigurationError("IMI_MARKET_SCAN_INTERVAL_MINUTES must be an integer") from exc
    if not 15 <= interval <= 1440:
        raise MarketScanConfigurationError("market scan interval must be between 15 and 1440 minutes")
    return {"symbols": symbols, "interval_minutes": interval}


def _atomic_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def run_scheduled_market_scan(
    snapshot_registry: SnapshotRegistry,
    *,
    symbols: list[str],
    provider_fetcher: Callable[[str, str], dict] | None = None,
    scanner: Callable[[MarketSnapshot], dict] | None = None,
    discoverer: Callable[[MarketSnapshot], dict] | None = None,
    candidate_registrar: Callable[[dict, list[dict]], dict] | None = None,
    output_dir: str | Path | None = None,
    now: datetime | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    signal_store: Any | None = None,
    calendar_provider: Callable[[str, str, dict[str, Any] | None], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Poll every family/symbol timeframe; isolate failures and persist the report."""
    if not isinstance(symbols, list) or not symbols or len(symbols) > 20:
        raise MarketScanConfigurationError("symbols must be a non-empty list of at most 20 pairs")
    normalized = [item.strip().upper() if isinstance(item, str) else "" for item in symbols]
    if any(not _SYMBOL.fullmatch(item) for item in normalized) or len(set(normalized)) != len(normalized):
        raise MarketScanConfigurationError("symbols must be unique six-letter currency pairs")
    provider_fetcher = provider_fetcher or fetch_provider_snapshot
    scanner = scanner or run_specialist_scanners
    discoverer = discoverer or discover_opportunities
    candidate_registrar = candidate_registrar or register_discovery_candidates
    scan_started = now or datetime.now(timezone.utc)
    if scan_started.tzinfo is None or scan_started.utcoffset() is None:
        raise MarketScanConfigurationError("now must be timezone-aware")

    items = []
    for symbol in normalized:
        for family, timeframe in FAMILY_TIMEFRAMES.items():
            item: dict[str, Any] = {
                "symbol": symbol, "family": family, "timeframe": timeframe,
                "status": "PENDING",
            }
            if os.getenv("IMI_MARKET_DATA_PROVIDER", "generic").strip().lower() == "stooq" and timeframe != "D1":
                item.update({"status": "SKIPPED_UNSUPPORTED_TIMEFRAME", "reason": "Free Stooq adapter provides daily history only; intraday data is unavailable and no fallback is permitted."})
                items.append(item)
                if progress_callback is not None:
                    progress_callback({"completed_scans": sum(x["status"] in {"COMPLETED", "FAILED_CLOSED", "SKIPPED_UNSUPPORTED_TIMEFRAME"} for x in items), "requested_scans": len(normalized) * len(FAMILY_TIMEFRAMES), "last_item": dict(item)})
                continue
            try:
                payload = provider_fetcher(symbol, timeframe)
                if not isinstance(payload, dict):
                    raise ValueError("provider fetcher did not return a snapshot object")
                if str(payload.get("symbol", "")).upper() != symbol:
                    raise ValueError("provider snapshot symbol mismatch")
                if str(payload.get("timeframe", "")).upper() != timeframe:
                    raise ValueError("provider snapshot timeframe mismatch")
                source_time = datetime.fromisoformat(
                    str(payload.get("source_timestamp", "")).replace("Z", "+00:00")
                )
                if source_time.tzinfo is None or source_time.utcoffset() is None:
                    raise ValueError("provider source_timestamp must include a timezone")
                # Validate each response against the clock at the time it was fetched.
                # A single scan-start timestamp can incorrectly mark later provider
                # responses as future-dated when a multi-symbol scan takes minutes.
                reference_now = now or datetime.now(timezone.utc)
                age_seconds = (reference_now.astimezone(timezone.utc) - source_time.astimezone(timezone.utc)).total_seconds()
                freshness_limits = {"M5": 3600, "M15": 7200, "H1": 43200, "D1": 345600}
                if age_seconds < -60:
                    raise ValueError("provider snapshot is future-dated")
                if age_seconds > freshness_limits[timeframe]:
                    raise ValueError(f"provider snapshot is stale for {timeframe}; no fallback is permitted")
                stored = snapshot_registry.save(payload)
                if stored.get("status") not in {"STORED", "ALREADY_STORED"}:
                    raise ValueError("snapshot registry did not confirm storage")
                verified = snapshot_registry.get(payload["snapshot_id"])
                if verified is None or verified.get("checksum_sha256") != stored.get("checksum_sha256", verified.get("checksum_sha256")):
                    raise ValueError("stored snapshot could not be verified")
                snapshot = MarketSnapshot(
                    symbol=verified["symbol"], timeframe=verified["timeframe"],
                    candles=tuple(verified["candles"]), source=verified["source"],
                    source_timestamp=verified["source_timestamp"],
                    snapshot_id=verified["snapshot_id"], status="VALID",
                )
                snapshot.validate(min_bars=120)
                scanner_result = scanner(snapshot)
                discovery = discoverer(snapshot)
                opportunities = discovery.get("opportunities") if isinstance(discovery, dict) else None
                if not isinstance(opportunities, list):
                    raise ValueError("opportunity discovery returned no opportunity list")
                selected = [op for op in opportunities
                            if isinstance(op, dict) and op.get("family") == family]
                if len(selected) != 1:
                    raise ValueError("discovery must return exactly one candidate diagnostic for the requested family")
                candidate_result = candidate_registrar(verified, selected)
                technical_signal = None
                technical_signal_status = "NO_DIRECTIONAL_SETUP"
                if selected[0].get("candidate_direction") in {"BUY", "SELL"}:
                    try:
                        if symbol not in LIVE_SYMBOLS:
                            raise ValueError("symbol_not_covered_by_live_quote_provider")
                        live_data = fetch_biquote_live_quotes(symbols=(symbol,))
                        live_quote = next((q for q in live_data.get("quotes", [])
                                           if q.get("symbol") == symbol), None)
                        if not live_quote or live_quote.get("freshness") != "FRESH":
                            raise ValueError("live_quote_not_fresh")
                        technical_signal = build_technical_signal(
                            snapshot, selected[0], generated_at=reference_now
                        )
                        if technical_signal is None:
                            technical_signal_status = "TECHNICAL_RULES_NOT_CONFIRMED"
                        else:
                            entry = float(live_quote["ask"] if technical_signal["direction"] == "BUY"
                                          else live_quote["bid"])
                            spread = float(live_quote["spread"])
                            risk = float(technical_signal["risk_distance"])
                            if not math.isfinite(entry) or entry <= 0 or not math.isfinite(spread) or spread < 0:
                                raise ValueError("invalid_live_quote_geometry")
                            if risk <= 0 or spread > risk * 0.10:
                                raise ValueError("live_spread_too_wide_for_setup")
                            sign = 1.0 if technical_signal["direction"] == "BUY" else -1.0
                            technical_signal["entry"] = round(entry, 8)
                            technical_signal["stop_loss"] = round(entry - sign * risk, 8)
                            technical_signal["take_profits"] = [
                                round(entry + sign * risk * multiple, 8) for multiple in (1, 2, 3)
                            ]
                            technical_signal["entry_basis"] = "CURRENT_BIQUOTE_ASK_BID"
                            technical_signal["live_quote"] = {
                                "provider_id": live_data["provider_id"],
                                "bid": live_quote["bid"], "ask": live_quote["ask"],
                                "spread": live_quote["spread"],
                                "timestamp": live_quote["timestamp"],
                                "age_seconds": live_quote["quote_age_seconds"],
                                "freshness": live_quote["freshness"],
                                "entry_side": "ASK" if technical_signal["direction"] == "BUY" else "BID",
                            }
                            technical_signal_status = "LIVE_QUOTE_ANCHORED_TECHNICAL_PLAN"
                    except Exception as quote_exc:
                        technical_signal = None
                        technical_signal_status = type(quote_exc).__name__
                signal_record = {"status": "DISABLED_NOT_CONFIGURED"}
                if technical_signal is not None and signal_store is not None:
                    provider = calendar_provider or fetch_market_calendar_evidence
                    try:
                        calendar_evidence = provider(
                            symbol, family, technical_signal.get("live_quote")
                        )
                    except Exception:
                        # Provider failure is represented as missing evidence and
                        # the signal publisher's calendar gate fails closed.
                        calendar_evidence = None
                    signal_record = emit_live_data_signal(
                        snapshot,
                        technical_signal,
                        signal_store,
                        calendar_evidence=calendar_evidence,
                        now=reference_now,
                    )
                alert_delivery = send_research_candidate({**selected[0], "symbol": symbol, "family": family, "timeframe": timeframe, "snapshot_id": verified["snapshot_id"]})
                item.update({
                    "status": "COMPLETED",
                    "snapshot_id": verified["snapshot_id"],
                    "snapshot_sha256": verified["checksum_sha256"],
                    "source_timestamp": verified["source_timestamp"],
                    "scanner_suite": scanner_result,
                    "opportunity_discovery": selected[0],
                    "technical_signal": technical_signal,
                    "technical_signal_status": technical_signal_status,
                    "signal_record": signal_record,
                    "candidate_registration": candidate_result,
                    "signal_emission": (
                        signal_record.get("status", "NO_SIGNAL")
                        if signal_store is not None else "RESEARCH_ALERT_ONLY"
                    ),
                    "research_alert_delivery": alert_delivery,
                    "broker_execution": "DISABLED",
                })
            except Exception as exc:
                item.update({
                    "status": "FAILED_CLOSED",
                    "error_type": type(exc).__name__,
                    "reason": str(exc)[:400],
                    "candidate_registration": "NOT_ATTEMPTED_OR_FAILED",
                    "signal_emission": "DISABLED",
                    "broker_execution": "DISABLED",
                })
            items.append(item)
            if progress_callback is not None:
                progress_callback({"completed_scans": len(items), "requested_scans": len(normalized) * len(FAMILY_TIMEFRAMES), "last_item": dict(item)})

    completed_items = [item for item in items if item["status"] == "COMPLETED"]
    completed = len(completed_items)
    failed = len(items) - completed
    registration_results = [
        item.get("candidate_registration")
        for item in completed_items
        if isinstance(item.get("candidate_registration"), dict)
    ]
    registration_skips = sum(
        str(result.get("status", "")).startswith("SKIPPED")
        for result in registration_results
    )
    candidate_capture_status = (
        "NO_COMPLETED_SCANS" if not completed
        else "BLOCKED_PREREQUISITES" if registration_skips == completed
        else "PARTIAL" if registration_skips
        else "COMPLETED"
    )
    report = {
        "scan_id": "IMI-SCHEDULED-MARKET-SCAN-001",
        "run_id": scan_started.astimezone(timezone.utc).isoformat(),
        "status": "COMPLETED" if failed == 0 else "PARTIAL" if completed else "FAILED",
        "symbols": normalized,
        "family_timeframes": FAMILY_TIMEFRAMES,
        "requested_scans": len(items),
        "completed_scans": completed,
        "failed_scans": failed,
        "candidate_capture_status": candidate_capture_status,
        "candidate_capture_skipped": registration_skips,
        "candidate_registration_count": sum(
            int(result.get("registered", 0)) for result in registration_results
            if isinstance(result.get("registered", 0), int) and not isinstance(result.get("registered", 0), bool)
        ),
        "items": items,
        "interpretation": "VERIFIED_PROVIDER_SNAPSHOTS_WITH_RULE_BASED_TECHNICAL_SETUP_CANDIDATES",
        "scientific_approval": "NOT_GRANTED",
        "market_calendar_gate_policy": "REQUIRED_FAIL_CLOSED",
        "market_calendar_provider_status": "INJECTED" if calendar_provider is not None else "BUILT_IN_COMPOSITE_PROVIDER",
        "signal_emission": (
            "LIVE_DATA_SIGNAL_CARDS_UNVALIDATED"
            if any(item.get("signal_record", {}).get("status") == "LIVE_DATA_SIGNAL_CARD_CREATED" for item in completed_items)
            else "BLOCKED_MARKET_CALENDAR_GATE"
            if any(item.get("signal_record", {}).get("status") == "SKIPPED_MARKET_CALENDAR_GATE" for item in completed_items)
            else "NO_QUALIFIED_LIVE_SIGNAL" if signal_store is not None else "DISABLED"
        ),
        "live_data_signal_count": sum(
            1 for item in completed_items
            if item.get("signal_record", {}).get("status") == "LIVE_DATA_SIGNAL_CARD_CREATED"
        ),
        "broker_execution": "DISABLED",
        "trading": "DISABLED",
        "limitations": [
            "The provider must be operator-approved and licensed; configuration strings do not independently prove license validity.",
            "The job polls only while the host process and scheduler remain running.",
            "News, macro and external AI evidence are separate feeds and are not inferred from price candles.",
            "Directional technical setups use actual validated OHLC data and ATR-based SL/TP geometry; they are not statistically validated recommendations or calibrated probabilities.",
            "Actionable signal publication requires a fresh, complete, pair-specific market-calendar attestation; missing or unverified calendar providers fail closed.",
        ],
    }
    destination = Path(output_dir) if output_dir else Path(__file__).resolve().parents[2] / "data" / "audits"
    _atomic_report(destination / "market_scan_latest.json", report)
    archive = f"market_scan_{scan_started.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    _atomic_report(destination / archive, report)
    return report
