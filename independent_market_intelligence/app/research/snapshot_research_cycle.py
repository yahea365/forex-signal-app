"""Build bounded research hypotheses from checksum-verified stored market snapshots."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite

from app.research.market_feature_extractor import build_feature_timeline
from app.research.bounded_research_orchestrator import run_bounded_research_cycle
from app.research.need_driven_inventor import invent_from_need_report


def run_snapshot_research_cycle(
    snapshot: dict,
    observations: list[dict],
    *,
    timestamp_semantics: str,
    prior_needs: list[dict] | None = None,
    dxy_snapshot: dict | None = None,
    spread_by_timestamp: dict | None = None,
    spread_source: str | None = None,
    spread_snapshot_id: str | None = None,
    min_sample: int = 100,
    max_needs: int = 20,
    max_candidates_per_need: int = 2,
    blocked_tool_ids: set[str] | None = None,
) -> dict:
    """Extract latest point-in-time features and run one finite inventor cycle.

    The caller must obtain snapshot objects from SnapshotRegistry.get(), which
    verifies their stored checksum. Provider identity and licensing are not
    authenticated by this function and are explicitly reported as unverified.
    """
    if not isinstance(snapshot, dict):
        raise ValueError("stored market snapshot is required")
    required = ("snapshot_id", "symbol", "timeframe", "source", "source_timestamp",
                "checksum_sha256", "candles")
    if any(not isinstance(snapshot.get(key), str) or not snapshot[key].strip()
           for key in required[:-1]) or not isinstance(snapshot.get("candles"), list):
        raise ValueError("snapshot is missing immutable identity, provenance or candles")
    try:
        source_time = datetime.fromisoformat(snapshot["source_timestamp"].replace("Z", "+00:00"))
        candle_time = datetime.fromisoformat(
            str(snapshot["candles"][-1].get("timestamp")).replace("Z", "+00:00")
        )
        if source_time.tzinfo is None or source_time.utcoffset() is None:
            raise ValueError()
        if candle_time.tzinfo is None or candle_time.utcoffset() is None:
            raise ValueError()
        if abs((source_time.astimezone(timezone.utc) -
                candle_time.astimezone(timezone.utc)).total_seconds()) > 1:
            raise ValueError()
    except (IndexError, AttributeError, TypeError, ValueError) as exc:
        raise ValueError("snapshot source_timestamp must match the latest timezone-aware candle timestamp") from exc
    if dxy_snapshot is not None:
        if not isinstance(dxy_snapshot, dict):
            raise ValueError("DXY snapshot must be an immutable stored snapshot")
        if str(dxy_snapshot.get("symbol", "")).upper() not in {"DXY", "USDX"}:
            raise ValueError("DXY snapshot symbol must be DXY or USDX")
        if str(dxy_snapshot.get("timeframe", "")).upper() != str(snapshot["timeframe"]).upper():
            raise ValueError("DXY and traded-pair snapshot timeframes must match")
        if not all(isinstance(dxy_snapshot.get(key), str) and dxy_snapshot[key].strip()
                   for key in ("snapshot_id", "checksum_sha256", "source")):
            raise ValueError("DXY snapshot identity and provenance are required")
    spread_metadata = None
    if spread_by_timestamp is not None:
        if not isinstance(spread_by_timestamp, dict):
            raise ValueError("spread_by_timestamp must be a timestamp map")
        if not isinstance(spread_source, str) or not spread_source.strip():
            raise ValueError("spread_source is required with external spread observations")
        if not isinstance(spread_snapshot_id, str) or not spread_snapshot_id.strip():
            raise ValueError("spread_snapshot_id is required with external spread observations")
        spread_metadata = {
            "source": spread_source.strip(),
            "snapshot_id": spread_snapshot_id.strip(),
            "authentication": "NOT_PERFORMED",
            "license_verification": "NOT_PERFORMED",
        }
    elif spread_source is not None or spread_snapshot_id is not None:
        raise ValueError("spread provenance cannot be supplied without spread observations")

    timeline = build_feature_timeline(
        snapshot["candles"],
        dxy_candles=dxy_snapshot["candles"] if dxy_snapshot else None,
        spread_by_timestamp=spread_by_timestamp,
        timeframe=snapshot["timeframe"],
        timestamp_semantics=timestamp_semantics,
    )
    if not timeline:
        raise ValueError("feature timeline is empty")
    latest = timeline[-1]
    features = latest["features"]
    available_features = sorted(
        name for name, value in features.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        and isfinite(float(value))
    )
    cycle = run_bounded_research_cycle(
        observations=observations,
        diagnostics=[],
        available_features=available_features,
        min_sample=min_sample,
        max_needs=max_needs,
        max_candidates_per_need=max_candidates_per_need,
        blocked_tool_ids=blocked_tool_ids,
    )
    # Revisit persisted, unresolved diagnostic needs for this instrument. This lets
    # a closed forecast-error event be consumed by the inventor on the next market
    # snapshot without borrowing evidence across symbols or timeframes.
    if prior_needs is not None:
        if not isinstance(prior_needs, list):
            raise ValueError("prior_needs must be a list")
        current_needs = list(cycle["need_report"]["needs"])
        seen_need_ids = {item.get("need_id") for item in current_needs}
        prior_added = 0
        for item in prior_needs:
            if not isinstance(item, dict) or item.get("status") != "RESEARCH_NEEDED":
                continue
            context = item.get("context")
            if not isinstance(context, dict):
                continue
            if str(context.get("symbol", "")).upper() != str(snapshot["symbol"]).upper():
                continue
            context_timeframe = str(context.get("timeframe") or "UNKNOWN").upper()
            if context_timeframe not in {"UNKNOWN", str(snapshot["timeframe"]).upper()}:
                continue
            # A need discovered in one trading session must not be re-invented
            # using feature evidence from another session. Keep it pending until
            # a matching session snapshot arrives.
            context_session = str(context.get("session") or "UNKNOWN").upper()
            if context_session not in {"UNKNOWN", str(latest["session"]).upper()}:
                continue
            need_id = item.get("need_id")
            if not isinstance(need_id, str) or not need_id or need_id in seen_need_ids:
                continue
            current_needs.append(item)
            seen_need_ids.add(need_id)
            prior_added += 1
            if len(current_needs) >= max_needs:
                break
        cycle["need_report"]["needs"] = current_needs[:max_needs]
        cycle["need_report"]["need_count"] = len(cycle["need_report"]["needs"])
        cycle["need_report"]["persisted_prior_need_count"] = prior_added
        invention = invent_from_need_report(
            need_report=cycle["need_report"],
            available_features=available_features,
            max_candidates_per_need=max_candidates_per_need,
            blocked_tool_ids=blocked_tool_ids,
        )
        cycle["invention"] = invention
        cycle["budgets"]["actual_needs"] = cycle["need_report"]["need_count"]
        cycle["budgets"]["actual_proposals"] = invention["proposal_count"]
        cycle_identity = json.dumps({
            "snapshot_id": snapshot["snapshot_id"],
            "need_ids": sorted(item.get("need_id", "") for item in current_needs),
            "proposal_ids": sorted(item["tool_id"] for item in invention["proposals"]),
        }, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        cycle["cycle_id"] = "CYCLE-" + sha256(cycle_identity.encode("utf-8")).hexdigest()[:20].upper()
    cycle["market_feature_evidence"] = {
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_checksum_sha256": snapshot["checksum_sha256"],
        "symbol": str(snapshot["symbol"]).upper(),
        "timeframe": str(snapshot["timeframe"]).upper(),
        "source": snapshot["source"],
        "source_timestamp": snapshot["source_timestamp"],
        "timestamp_semantics": timestamp_semantics,
        "feature_timestamp": latest["timestamp"],
        "session": latest["session"],
        "latest_features": features,
        "available_features": available_features,
        "unavailable_features": sorted(set(features) - set(available_features)),
        "dxy_snapshot_id": dxy_snapshot.get("snapshot_id") if dxy_snapshot else None,
        "dxy_checksum_sha256": dxy_snapshot.get("checksum_sha256") if dxy_snapshot else None,
        "spread_metadata": spread_metadata,
        "source_authentication": "NOT_PERFORMED",
        "source_license_verification": "NOT_PERFORMED",
        "snapshot_integrity": "CHECKSUM_VERIFIED_BY_SNAPSHOT_REGISTRY",
        "feature_policy": "POINT_IN_TIME_ONLY; MISSING_EXTERNAL_FEATURES_REMAIN_UNAVAILABLE",
    }
    cycle["available_features_source"] = "DERIVED_FROM_CHECKSUM_VERIFIED_STORED_SNAPSHOT"
    cycle["caller_supplied_feature_list_used"] = False
    return cycle
