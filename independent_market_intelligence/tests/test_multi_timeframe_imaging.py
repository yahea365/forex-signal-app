from types import SimpleNamespace

from app.research.multi_timeframe_imaging import scan_timeframe_stack


def _snapshot(timeframe, stamp, trend=1):
    candles = []
    for i in range(80):
        close = 1.1 + trend * i * 0.00001
        candles.append({
            "timestamp": i + 1,
            "open": close - 0.000005,
            "high": close + 0.00001,
            "low": close - 0.00001,
            "close": close,
        })
    return SimpleNamespace(
        symbol="EURUSD", timeframe=timeframe, candles=tuple(candles),
        source="licensed-provider", source_timestamp=stamp,
        snapshot_id=f"EURUSD-{timeframe}-{stamp}",
        validate=lambda: None,
    )


def test_multi_timeframe_scan_reports_aligned_context_and_expected_gaps():
    primary = _snapshot("M5", "2026-12-20T10:00:00+00:00")
    h1 = _snapshot("H1", "2026-12-20T09:55:00+00:00")
    result = scan_timeframe_stack(primary, [h1], expected_timeframes=["H1", "H4"])
    assert result["scanner_id"] == "IMI-MULTI-TIMEFRAME-001"
    assert result["status"] == "PARTIAL"
    assert result["timeframe_count"] == 2
    assert result["missing_context_timeframes"] == ["H4"]
    assert result["future_data_used"] is False
    assert result["signal_emission"] == "DISABLED"


def test_multi_timeframe_scan_rejects_future_and_cross_symbol_context():
    primary = _snapshot("M5", "2026-12-20T10:00:00+00:00")
    future = _snapshot("H1", "2026-12-20T10:01:00+00:00")
    other = _snapshot("H4", "2026-12-20T09:50:00+00:00")
    other.symbol = "GBPUSD"
    result = scan_timeframe_stack(primary, [future, other], expected_timeframes=["H1", "H4"])
    assert result["status"] == "PARTIAL"
    assert result["timeframe_count"] == 1
    assert result["missing_context_timeframes"] == ["H1", "H4"]
    assert len(result["rejected_context_snapshots"]) == 2
