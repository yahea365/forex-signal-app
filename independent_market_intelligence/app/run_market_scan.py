"""CLI entrypoint for the isolated IMI scheduled research scan."""
from __future__ import annotations

import json
import os
from pathlib import Path
from dotenv import load_dotenv

from app.data.snapshot_registry import SnapshotRegistry
from app.research.scheduled_market_scan import market_scan_config, run_scheduled_market_scan


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env")
    config = market_scan_config()
    if config is None:
        print(json.dumps({"status": "DISABLED", "reason": "IMI_MARKET_SCAN_ENABLED is false"}))
        return 0
    registry = SnapshotRegistry(str(root / "data" / "snapshots.sqlite3"))
    report = run_scheduled_market_scan(
        registry, symbols=config["symbols"], output_dir=root / "data" / "market_scans"
    )
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    statuses = [item.get("status") for item in report.get("items", [])]
    return 0 if statuses and any(s == "COMPLETED" for s in statuses) else 2


if __name__ == "__main__":
    raise SystemExit(main())
