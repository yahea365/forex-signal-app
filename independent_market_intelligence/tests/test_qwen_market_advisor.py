from datetime import datetime, timedelta, timezone

from scripts.qwen_market_advisor import select_latest_fresh_snapshots, run_market_advisory


NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


def _row(tf, stamp, *, symbol="EURUSD", source="BIQUOTE_PUBLIC_MT5_FEED", count=200):
    return {
        "snapshot_id": f"{symbol}-{tf}-{stamp.isoformat()}",
        "symbol": symbol, "timeframe": tf, "source": source,
        "source_timestamp": stamp.isoformat(), "candle_count": count,
    }


def test_selects_latest_fresh_biquote_snapshot_per_horizon():
    rows = [
        _row("M5", NOW - timedelta(minutes=10)),
        _row("M5", NOW - timedelta(minutes=2), symbol="GBPUSD"),
        _row("M15", NOW - timedelta(hours=1)),
        _row("H1", NOW - timedelta(days=1)),
        _row("D1", NOW - timedelta(days=6)),
    ]
    selected = select_latest_fresh_snapshots(rows, now=NOW)
    assert [item["timeframe"] for item in selected] == ["M5", "M15", "H1", "D1"]
    assert selected[0]["symbol"] == "GBPUSD"


def test_rejects_stale_untrusted_or_short_snapshots():
    rows = [
        _row("M5", NOW - timedelta(hours=7)),
        _row("M15", NOW - timedelta(hours=1), source="UNVERIFIED"),
        _row("H1", NOW - timedelta(hours=1), count=119),
        _row("D1", NOW + timedelta(minutes=5)),
    ]
    assert select_latest_fresh_snapshots(rows, now=NOW) == []


def test_market_advisor_deduplicates_and_only_delivers_validated_local_qwen_candidates():
    rows = [_row("M5", NOW - timedelta(minutes=2))]
    class Snapshots:
        def list(self, limit):
            assert limit == 500
            return rows
    class Candidates:
        def list_candidates(self, limit):
            assert limit == 500
            return [{"candidate": {"scope_id": "AI-SCOPE-SCALP-001",
                                   "snapshot_id": rows[0]["snapshot_id"]}}]
    calls = []
    summary = run_market_advisory(
        Snapshots(), Candidates(),
        lambda snapshot_id, scope_id: calls.append((snapshot_id, scope_id)),
        now=NOW,
    )
    assert calls == []
    assert summary["items"][0]["status"] == "SKIPPED_ALREADY_ADVISED"
    assert summary["signal_emission"] == "DISABLED"
    assert summary["broker_and_live_trading"] == "DISABLED"


def test_market_advisor_records_candidate_delivery_without_promoting_it():
    row = _row("M5", NOW - timedelta(minutes=2))
    class Snapshots:
        def list(self, limit):
            return [row]
    class Candidates:
        def list_candidates(self, limit):
            return []
    def generate(snapshot_id, scope_id):
        return {
            "candidate_id": "IAI-test",
            "review_status": "PENDING_CHIEF_REVIEW",
            "candidate": {
                "snapshot_id": snapshot_id, "scope_id": scope_id,
                "model": {"provider_id": "OLLAMA"},
            },
        }
    summary = run_market_advisory(Snapshots(), Candidates(), generate, now=NOW)
    assert summary["candidates_delivered"] == 1
    assert summary["items"][0]["status"] == "CANDIDATE_DELIVERED_TO_CHIEF"
    assert summary["items"][0]["review_status"] == "PENDING_CHIEF_REVIEW"
    assert summary["chief_approval_required"] is True
