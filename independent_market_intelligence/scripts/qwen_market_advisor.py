#!/usr/bin/env python3
"""Bounded local-Qwen market advisory pass over immutable, verified IMI snapshots.

One newest fresh BiQuote snapshot is considered for each of the four IMI horizons.
The existing candidate generator validates evidence and writes only to the
independent-AI research ledger/Chief inbox; this script never emits signals or trades.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

SCOPES = {
    "M5": ("AI-SCOPE-SCALP-001", timedelta(hours=6)),
    "M15": ("AI-SCOPE-SWING-001", timedelta(hours=36)),
    "H1": ("AI-SCOPE-MULTI-DAY-001", timedelta(days=3)),
    "D1": ("AI-SCOPE-TURNING-POINT-001", timedelta(days=7)),
}
EXPECTED_SOURCE = "biquote_public_mt5_feed"


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("source_timestamp must be timezone-aware ISO-8601")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("source_timestamp must be timezone-aware ISO-8601")
    return parsed.astimezone(timezone.utc)


def select_latest_fresh_snapshots(rows: list[dict], *, now: datetime | None = None) -> list[dict]:
    """Return at most one newest eligible verified snapshot per family horizon."""
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    selected: dict[str, tuple[datetime, dict]] = {}
    for row in rows:
        timeframe = str(row.get("timeframe", "")).upper()
        if timeframe not in SCOPES:
            continue
        if str(row.get("source", "")).casefold() != EXPECTED_SOURCE:
            continue
        if int(row.get("candle_count", 0) or 0) < 120:
            continue
        try:
            stamp = _timestamp(row.get("source_timestamp"))
        except (TypeError, ValueError):
            continue
        age = (current - stamp).total_seconds()
        max_age = SCOPES[timeframe][1].total_seconds()
        if age < -120 or age > max_age:
            continue
        prior = selected.get(timeframe)
        if prior is None or stamp > prior[0]:
            selected[timeframe] = (stamp, row)
    return [
        {"snapshot_id": selected[tf][1]["snapshot_id"],
         "scope_id": SCOPES[tf][0], "timeframe": tf,
         "symbol": str(selected[tf][1].get("symbol", "")).upper(),
         "source_timestamp": selected[tf][1]["source_timestamp"]}
        for tf in ("M5", "M15", "H1", "D1") if tf in selected
    ]


def run_market_advisory(
    snapshot_registry: Any,
    candidate_registry: Any,
    generate: Callable[[str, str], dict],
    *,
    now: datetime | None = None,
) -> dict:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    rows = snapshot_registry.list(limit=500)
    selected = select_latest_fresh_snapshots(rows, now=current)
    prior = candidate_registry.list_candidates(limit=500)
    existing = {
        (item.get("candidate") or {}).get("scope_id", ""),
        (item.get("candidate") or {}).get("snapshot_id", ""),
    }
    # Store exact (scope, snapshot) keys; avoid re-running Qwen on unchanged data.
    existing_keys = {
        ((item.get("candidate") or {}).get("scope_id"),
         (item.get("candidate") or {}).get("snapshot_id"))
        for item in prior
    }
    results = []
    failures = 0
    for item in selected:
        key = (item["scope_id"], item["snapshot_id"])
        if key in existing_keys:
            results.append({**item, "status": "SKIPPED_ALREADY_ADVISED"})
            continue
        try:
            record = generate(item["snapshot_id"], item["scope_id"])
            candidate = record.get("candidate") or {}
            model = candidate.get("model") or {}
            if (not record.get("candidate_id") or model.get("provider_id") != "OLLAMA"
                    or candidate.get("snapshot_id") != item["snapshot_id"]
                    or candidate.get("scope_id") != item["scope_id"]):
                raise RuntimeError("generated candidate did not match the requested local-Qwen snapshot/scope")
            results.append({**item, "status": "CANDIDATE_DELIVERED_TO_CHIEF",
                            "candidate_id": record["candidate_id"],
                            "review_status": record.get("review_status", "PENDING_CHIEF_REVIEW")})
            existing_keys.add(key)
        except Exception as exc:
            status_code = getattr(exc, "status_code", None)
            detail = getattr(exc, "detail", str(exc))
            deferred = status_code == 503 and "resource guard" in str(detail).casefold()
            results.append({**item,
                            "status": "DEFERRED_RESOURCE_GUARD" if deferred else "FAILED",
                            "reason": str(detail)[:400]})
            if not deferred:
                failures += 1
    delivered = sum(x["status"] == "CANDIDATE_DELIVERED_TO_CHIEF" for x in results)
    return {
        "contract_version": "imi-qwen-market-advisory-run-v1",
        "generated_at": current.isoformat(),
        "provider": "OLLAMA",
        "model": os.getenv("IMI_INDEPENDENT_AI_MODEL_ID", "qwen2.5-coder:3b"),
        "mode": "ADVISORY_ONLY",
        "snapshots_considered": len(rows),
        "horizons_available": len(selected),
        "candidates_delivered": delivered,
        "failures": failures,
        "signal_emission": "DISABLED",
        "chief_approval_required": True,
        "broker_and_live_trading": "DISABLED",
        "items": results,
        "status": ("PARTIAL_FAILURE" if failures else
                   "COMPLETED" if selected else "NO_FRESH_VERIFIED_SNAPSHOTS"),
    }


def main() -> int:
    from app.data.snapshot_registry import SnapshotRegistry
    from app.research.independent_ai_family import REGISTRY
    from app.research.independent_ai_generator import (
        GenerateInput, SNAPSHOTS, generate_independent_ai_candidate,
    )

    # Use the deployed runtime's immutable data and model configuration.
    if not os.getenv("IMI_API_TOKEN"):
        raise SystemExit("IMI_API_TOKEN is unavailable; market advisory stopped.")
    if SNAPSHOTS.path != SnapshotRegistry(str(Path(__file__).resolve().parents[1] / "data" / "snapshots.sqlite3")).path:
        # This is informational only: the generator's own registry remains authoritative.
        print("QWEN_MARKET_SNAPSHOT_REGISTRY=DEPLOYED_RUNTIME")

    def generate(snapshot_id: str, scope_id: str) -> dict:
        return generate_independent_ai_candidate(
            GenerateInput(snapshot_id=snapshot_id, scope_id=scope_id),
            authorization="Bearer " + os.environ["IMI_API_TOKEN"],
        )

    summary = run_market_advisory(SNAPSHOTS, REGISTRY, generate)
    output_dir = Path(os.getenv("IMI_QWEN_MARKET_REPORT_DIR", str(Path.home() / "imi-runtime" / "audits" / "qwen-market")))
    output_dir.mkdir(parents=True, exist_ok=True)
    report = output_dir / f"QWEN_MARKET_ADVISORY_{time.strftime('%Y%m%d_%H%M%S', time.gmtime())}Z.json"
    temporary = report.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, report)
    print("QWEN_MARKET_REPORT=" + str(report))
    print("QWEN_MARKET_SUMMARY=" + json.dumps({
        key: summary[key] for key in (
            "status", "horizons_available", "candidates_delivered",
            "failures", "signal_emission", "broker_and_live_trading"
        )
    }, ensure_ascii=False))
    return 1 if summary["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
