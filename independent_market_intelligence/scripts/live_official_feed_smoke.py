"""Manual, read-only smoke check against configured official agency feeds."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Executed as a file by GitHub Actions: add the application root explicitly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.providers.adapters import OfficialReleaseFeedProvider


def main() -> int:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=366)
    base = OfficialReleaseFeedProvider()
    report = {
        "checked_at": now.isoformat(),
        "window_start": start.isoformat(),
        "window_end": now.isoformat(),
        "mode": "LIVE_READ_ONLY_NO_LEDGER_WRITE",
        "feeds": [],
    }
    for feed_id, config in sorted(base.feeds.items()):
        provider = OfficialReleaseFeedProvider(
            feeds={feed_id: config},
            timeout_seconds=20,
        )
        try:
            records = provider.fetch_releases(start, now)
            report["feeds"].append({
                "feed_id": feed_id,
                "status": "HTTP_XML_PARSE_OK",
                "record_count_in_window": len(records),
                "currencies": sorted({row["currency"] for row in records}),
                "event_families": sorted({row["event_family"] for row in records}),
                "latest_source_timestamp": max(
                    (row["actual_published_at"] for row in records), default=None
                ),
                "cryptographic_authentication": "NOT_PERFORMED",
            })
        except Exception as exc:
            report["feeds"].append({
                "feed_id": feed_id,
                "status": "FAILED",
                "error_type": type(exc).__name__,
                "error": str(exc)[:240],
            })
    successes = sum(item["status"] == "HTTP_XML_PARSE_OK" for item in report["feeds"])
    report["summary"] = {
        "configured_feed_count": len(report["feeds"]),
        "reachable_and_parseable_count": successes,
        "failed_count": len(report["feeds"]) - successes,
        "pass": successes == len(report["feeds"]),
    }
    output = Path("live-official-feed-smoke.json")
    output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["summary"]["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
