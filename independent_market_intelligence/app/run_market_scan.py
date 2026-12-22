"""CLI for opt-in IMI market scan and/or free public context collection."""
from __future__ import annotations

import json
import os
from pathlib import Path
from dotenv import load_dotenv

from app.data.snapshot_registry import SnapshotRegistry
from app.data.free_public_adapters import fetch_free_context_bundle
from app.research.scheduled_market_scan import market_scan_config, run_scheduled_market_scan


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    config = market_scan_config()
    context_enabled = os.getenv("IMI_FREE_CONTEXT_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
    if config is None and not context_enabled:
        print(json.dumps({"status": "DISABLED", "reason": "IMI_MARKET_SCAN_ENABLED and IMI_FREE_CONTEXT_ENABLED are false"}))
        return 0
    if config is None:
        report = {"status": "FREE_CONTEXT_ONLY", "items": [], "trading": "DISABLED", "signal_emission": "DISABLED"}
    else:
        registry = SnapshotRegistry(str(root / "data" / "snapshots.sqlite3"))
        report = run_scheduled_market_scan(
            registry, symbols=config["symbols"], output_dir=root / "data" / "market_scans"
        )
    if context_enabled:
        report["free_public_context"] = fetch_free_context_bundle()
        report["context_authority"] = "CONTEXT_ONLY_NO_SIGNAL_VOTE_NO_ORDER"
    output = root / "data" / "market_scans" / "latest_scan_with_context.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    statuses = [item.get("status") for item in report.get("items", [])]
    if config is None:
        return 0
    return 0 if statuses and any(s == "COMPLETED" for s in statuses) else 2


if __name__ == "__main__":
    raise SystemExit(main())
