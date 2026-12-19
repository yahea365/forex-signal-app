"""Family-isolated timeframe snapshots for the independent market-intelligence lab.

This adapter keeps each horizon's candle stream and provenance separate. It
only produces shadow research assessments; it does not issue tradable signals.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any

from app.research.central_brain import FAMILIES, SUPPORTED_SYMBOLS, run_central_brain
from app.research.decision_engine import arbitrate_family
from app.research.forecast_horizons import build_family_horizons
from app.research.event_state import derive_event_state


def _aware(value: Any, label: str) -> datetime:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        result = datetime.fromtimestamp(float(value), timezone.utc)
    elif isinstance(value, str):
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError(f"{label} must be a timezone-aware timestamp")
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError(f"{label} must be a timezone-aware timestamp")
    return result


def _validate_family_payload(family: str, symbol: str, candles: list[dict],
                             metadata: dict) -> dict:
    if family not in FAMILIES:
        raise ValueError(f"unsupported family: {family}")
    if symbol not in SUPPORTED_SYMBOLS:
        raise ValueError(f"unsupported symbol: {symbol}")
    if not isinstance(candles, list) or len(candles) < 60:
        raise ValueError(f"{family}/{symbol} requires at least 60 candles")
    required = ("data_source", "data_version", "timeframe", "source_timestamp", "snapshot_id")
    if not isinstance(metadata, dict) or any(
        not isinstance(metadata.get(key), str) or not metadata[key].strip()
        for key in required
    ):
        raise ValueError(f"{family}/{symbol} requires complete snapshot metadata")
    timeframe = metadata["timeframe"].strip().upper()
    horizon = build_family_horizons(timeframe)
    last_candle_time = _aware(candles[-1].get("timestamp"), "latest candle timestamp")
    source_time = _aware(metadata["source_timestamp"], "source_timestamp")
    if abs((source_time - last_candle_time).total_seconds()) > 1:
        raise ValueError(f"{family}/{symbol} source_timestamp must match its latest candle")
    previous = None
    for index, candle in enumerate(candles):
        current = _aware(candle.get("timestamp"), f"candle[{index}].timestamp")
        if previous is not None and current <= previous:
            raise ValueError(f"{family}/{symbol} candle timestamps must be strictly increasing")
        previous = current
    return {
        "data_source": metadata["data_source"].strip(),
        "data_version": metadata["data_version"].strip(),
        "timeframe": timeframe,
        "source_timestamp": source_time.isoformat(),
        "snapshot_id": metadata["snapshot_id"].strip(),
        "horizon": horizon[family],
        "latest_candle_timestamp": last_candle_time.isoformat(),
        "candle_count": len(candles),
    }



def _build_dxy_context(family: str, symbol_map: dict, metadata_map: dict,
                       dxy_record: dict | None) -> dict | None:
    if dxy_record is None:
        return None
    if not isinstance(dxy_record, dict):
        raise ValueError(f"{family} DXY record must be an object")
    candles = dxy_record.get("candles")
    metadata = dxy_record.get("metadata")
    if not isinstance(candles, list) or len(candles) < 60:
        raise ValueError(f"{family} DXY snapshot requires at least 60 candles")
    required = ("symbol", "data_source", "data_version", "timeframe",
                "source_timestamp", "snapshot_id")
    if not isinstance(metadata, dict) or any(
        not isinstance(metadata.get(key), str) or not metadata[key].strip()
        for key in required
    ):
        raise ValueError(f"{family} DXY metadata is incomplete")
    if metadata["symbol"].strip().upper() not in {"DXY", "USDX"}:
        raise ValueError(f"{family} DXY metadata symbol must be DXY or USDX")
    timeframe = metadata["timeframe"].strip().upper()
    if timeframe not in {"M1", "M5", "M15", "M30", "H1", "H4", "D1"}:
        raise ValueError(f"{family} DXY timeframe is unsupported")
    source_time = _aware(metadata["source_timestamp"], "DXY source_timestamp")
    dxy_times = []
    dxy_closes = []
    previous = None
    for index, candle in enumerate(candles):
        current = _aware(candle.get("timestamp"), f"DXY candle[{index}].timestamp")
        close = candle.get("close")
        if (isinstance(close, bool) or not isinstance(close, (int, float))
                or not isfinite(float(close)) or float(close) <= 0):
            raise ValueError(f"{family} DXY candle[{index}] has invalid close")
        if previous is not None and current <= previous:
            raise ValueError(f"{family} DXY timestamps must be strictly increasing")
        previous = current
        dxy_times.append(current)
        dxy_closes.append(float(close))
    if abs((source_time - dxy_times[-1]).total_seconds()) > 1:
        raise ValueError(f"{family} DXY source_timestamp must match its latest candle")

    expected_times = None
    for symbol, pair_candles in symbol_map.items():
        pair_meta = metadata_map[symbol]
        if pair_meta["timeframe"].strip().upper() != timeframe:
            raise ValueError(f"{family} DXY timeframe must match every pair snapshot")
        pair_times = [_aware(row.get("timestamp"), f"{family}/{symbol} candle timestamp")
                      for row in pair_candles]
        if expected_times is None:
            expected_times = pair_times
        elif pair_times != expected_times:
            raise ValueError(f"{family} pair snapshots must share exact timestamps when DXY is supplied")
    if dxy_times != expected_times:
        raise ValueError(f"{family} DXY timestamps must exactly match pair candles; interpolation is forbidden")

    change = dxy_closes[-1] / dxy_closes[-21] - 1.0
    usd_direction = "USD_STRONG" if change > 1e-10 else (
        "USD_WEAK" if change < -1e-10 else "USD_NEUTRAL"
    )
    return {
        "status": "AVAILABLE_UNVERIFIED_SOURCE",
        "usd_direction": usd_direction,
        "return_20_bars": round(change, 8),
        "snapshot_id": metadata["snapshot_id"].strip(),
        "data_source": metadata["data_source"].strip(),
        "data_version": metadata["data_version"].strip(),
        "timeframe": timeframe,
        "as_of_timestamp": dxy_times[-1].isoformat(),
        "timestamp_alignment": "EXACT_CANDLE_TIMESTAMP_MATCH",
        "source_authentication": "NOT_PERFORMED",
        "license_verification": "NOT_PERFORMED",
        "used_as_directional_vote": False,
        "hard_veto": False,
        "policy": "CONTEXT_ONLY_NO_HARD_VETO",
    }

def run_family_timeframe_analysis(
    family_snapshots: dict[str, dict[str, list[dict]]],
    snapshot_metadata: dict[str, dict[str, dict]],
    max_candidates: int = 12,
    specialist_inputs: dict[str, dict] | None = None,
    dxy_snapshots: dict[str, dict] | None = None,
) -> dict:
    """Analyze each family only from that family's explicitly supplied snapshots."""
    if not isinstance(family_snapshots, dict) or not family_snapshots:
        raise ValueError("family_snapshots must contain at least one family")
    if not isinstance(snapshot_metadata, dict) or set(snapshot_metadata) != set(family_snapshots):
        raise ValueError("snapshot_metadata family keys must exactly match family_snapshots")
    if not 1 <= max_candidates <= 12:
        raise ValueError("max_candidates must be between 1 and 12")

    family_results = {}
    all_decisions = []
    for raw_family, symbol_map in family_snapshots.items():
        family = str(raw_family).upper()
        if family not in FAMILIES:
            raise ValueError(f"unsupported family: {family}")
        if not isinstance(symbol_map, dict) or not symbol_map:
            raise ValueError(f"{family} must contain at least one symbol snapshot")
        meta_map = snapshot_metadata[raw_family]
        if not isinstance(meta_map, dict) or set(meta_map) != set(symbol_map):
            raise ValueError(f"{family} metadata symbols must exactly match its snapshots")
        normalized_snapshots = {}
        normalized_metadata = {}
        for raw_symbol, candles in symbol_map.items():
            symbol = str(raw_symbol).upper()
            if symbol in normalized_snapshots:
                raise ValueError(f"duplicate normalized symbol in {family}: {symbol}")
            normalized_snapshots[symbol] = candles
            normalized_metadata[symbol] = _validate_family_payload(
                family, symbol, candles, meta_map[raw_symbol]
            )

        # External specialist evidence is also scoped by family. A timestamped
        # macro/news/quote record supplied for one timeframe must not leak into
        # another family's analysis.
        family_inputs = (specialist_inputs or {}).get(raw_family, {})
        if not isinstance(family_inputs, dict):
            raise ValueError(f"{family} specialist_inputs must be an object keyed by symbol")

        # Event state is derived independently for each symbol/family snapshot.
        # The candle timestamp is the sole as-of clock; later calendar retrieval
        # is rejected by the event-state contract as look-ahead.
        scoped_inputs = {}
        event_states = {}
        for symbol in normalized_snapshots:
            supplied = family_inputs.get(symbol, {})
            if not isinstance(supplied, dict):
                raise ValueError(f"{family}/{symbol} specialist input must be an object")
            scoped = dict(supplied)
            news_input = dict(scoped.get("news") or {})
            records = news_input.get("calendar_records")
            source = news_input.get("calendar_source") or news_input.get("source")
            retrieved = news_input.get("calendar_retrieved_at") or news_input.get("retrieved_at")
            if isinstance(records, list) and source and retrieved:
                event_state = derive_event_state(
                    symbol=symbol,
                    as_of_timestamp=normalized_metadata[symbol]["latest_candle_timestamp"],
                    calendar_records=records,
                    calendar_source=source,
                    calendar_retrieved_at=retrieved,
                    pre_event_window_seconds=news_input.get("pre_event_window_seconds", 900),
                    release_window_seconds=news_input.get("release_window_seconds", 300),
                    post_release_window_seconds=news_input.get("post_release_window_seconds", 1800),
                )
                confirmed_ids = {
                    item["evidence_id"] for item in event_state.get("events", [])
                    if item.get("state") == "POST_RELEASE"
                }
                news_input["events"] = [
                    {**row, "consensus": row.get("consensus", row.get("estimate"))}
                    for row in records
                    if isinstance(row, dict)
                    and row.get("actual_published_at")
                    and str(row.get("evidence_id") or row.get("revision_id") or "") in confirmed_ids
                ]
                news_input["source"] = str(source)
                news_input["source_timestamp"] = str(retrieved)
            else:
                event_state = {
                    "state": "UNKNOWN",
                    "reason": "SOURCE_ATTRIBUTED_CALENDAR_RECORDS_AND_RETRIEVAL_TIME_REQUIRED",
                    "news_tool_policy": "BLOCKED",
                    "normal_market_tool_policy": "BLOCKED",
                    "operational_promotion": "DISABLED",
                }
                news_input["events"] = []
            news_input["event_state"] = event_state
            scoped["news"] = news_input
            scoped_inputs[symbol] = scoped
            event_states[symbol] = event_state

        analysis = run_central_brain(
            normalized_snapshots,
            max_candidates=max_candidates,
            specialist_inputs=scoped_inputs,
        )
        assessments = [
            item for item in analysis["family_assessments"]
            if item["family"] == family
        ]
        assessment_by_symbol = {item["symbol"]: item for item in assessments}
        decisions = []
        dxy_base = _build_dxy_context(
            family, symbol_map, meta_map, (dxy_snapshots or {}).get(raw_family)
        )
        for symbol in normalized_snapshots:
            reports = list(analysis["specialist_reports"][symbol])
            if dxy_base is not None:
                usd_direction = dxy_base["usd_direction"]
                pair_direction = (
                    "BUY" if usd_direction == "USD_STRONG" else
                    "SELL" if usd_direction == "USD_WEAK" else "NEUTRAL"
                ) if symbol == "USDJPY" else (
                    "SELL" if usd_direction == "USD_STRONG" else
                    "BUY" if usd_direction == "USD_WEAK" else "NEUTRAL"
                )
                dxy_report = {
                    "specialist": "DXY_CONTEXT",
                    **dxy_base,
                    "pair_context_direction": pair_direction,
                }
            else:
                dxy_report = {
                    "specialist": "DXY_CONTEXT",
                    "status": "EVIDENCE_PENDING",
                    "usd_direction": "UNKNOWN",
                    "pair_context_direction": "UNKNOWN",
                    "used_as_directional_vote": False,
                    "hard_veto": False,
                    "policy": "CONTEXT_ONLY_NO_HARD_VETO",
                }
            reports.append(dxy_report)
            decisions.append({
                "symbol": symbol,
                **arbitrate_family(
                    assessment_by_symbol[symbol],
                    analysis["contexts"][symbol],
                    reports,
                ),
            })
        for decision in decisions:
            decision["timeframe_provenance"] = normalized_metadata[decision["symbol"]]
        all_decisions.extend(decisions)
        family_results[family] = {
            "snapshots": normalized_metadata,
            "assessments": assessments,
            "final_decisions": decisions,
            "context_by_symbol": analysis["contexts"],
            "specialist_reports": {
                symbol: analysis["specialist_reports"][symbol] + [{
                    "specialist": "DXY_CONTEXT",
                    **(dxy_base or {
                        "status": "EVIDENCE_PENDING",
                        "usd_direction": "UNKNOWN",
                        "pair_context_direction": "UNKNOWN",
                        "used_as_directional_vote": False,
                        "hard_veto": False,
                        "policy": "CONTEXT_ONLY_NO_HARD_VETO",
                    }),
                }]
                for symbol in normalized_snapshots
            },
            "dxy_context": dxy_base or {
                "status": "EVIDENCE_PENDING",
                "policy": "CONTEXT_ONLY_NO_HARD_VETO",
                "reason": "No family-aligned DXY snapshot was supplied.",
            },
            "source_isolation": "FAMILY_SPECIFIC_SNAPSHOT_ONLY",
            "event_state_by_symbol": event_states,
        }

    return {
        "brain": "IMI_FAMILY_TIMEFRAME_ROUTER",
        "mode": "SHADOW_RESEARCH",
        "families_analyzed": list(family_results),
        "family_results": family_results,
        "decision_count": len(all_decisions),
        "decisions": all_decisions,
        "cross_family_data_policy": "NO_CROSS_FAMILY_CANDLE_SUBSTITUTION",
        "scores_are_probabilities": False,
        "signal_delivery": "DISABLED",
        "trade_execution": "DISABLED",
        "promotion": "DISABLED",
    }
