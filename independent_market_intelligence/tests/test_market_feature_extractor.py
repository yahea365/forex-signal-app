from datetime import datetime, timedelta, timezone

import pytest

from app.research.market_feature_extractor import build_feature_timeline, market_session


def _candles(count=80, offset=0.0):
    start = datetime(2026, 1, 15, tzinfo=timezone.utc)
    rows = []
    close = 1.1 + offset
    for i in range(count):
        close += (0.00015 if i % 3 else -0.00004) + i * 0.000001
        open_price = close - (0.00003 if i % 2 else -0.00002)
        spread = 0.00012 + (i % 5) * 0.00001
        rows.append({
            "timestamp": (start + timedelta(hours=i)).isoformat(),
            "open": open_price,
            "high": max(open_price, close) + spread,
            "low": min(open_price, close) - spread * (0.7 + (i % 4) * 0.1),
            "close": close,
        })
    return rows


def test_feature_timeline_is_point_in_time_and_has_explicit_availability():
    candles = _candles()
    full = build_feature_timeline(candles)
    prefix = build_feature_timeline(candles[:55])
    assert full[54]["features"] == prefix[54]["features"]
    assert full[54]["lookahead"] is False
    assert full[54]["features"]["EMA_ALIGNMENT"] is not None
    assert full[54]["features"]["MOMENTUM_Z"] is not None
    assert full[54]["features"]["ATR_PCT"] > 0
    assert full[54]["features"]["RSI"] is not None
    assert full[54]["features"]["SESSION_VOLATILITY_PERCENTILE"] is not None
    assert full[54]["features"]["DXY_RETURN_Z"] is None
    assert full[54]["features"]["SPREAD_BPS"] is None


def test_dxy_and_spread_are_only_populated_from_timestamp_aligned_sources():
    candles = _candles()
    dxy = _candles(offset=100.0)
    spreads = {row["timestamp"]: 0.8 for row in candles}
    timeline = build_feature_timeline(candles, dxy_candles=dxy, spread_by_timestamp=spreads)
    assert timeline[-1]["features"]["DXY_RETURN_Z"] is not None
    assert timeline[-1]["features"]["SPREAD_BPS"] == pytest.approx(0.8)
    shifted = _candles(offset=100.0)
    for row in shifted:
        row["timestamp"] = (datetime.fromisoformat(row["timestamp"]) + timedelta(days=10)).isoformat()
    without_alignment = build_feature_timeline(candles, dxy_candles=shifted)
    assert without_alignment[-1]["features"]["DXY_RETURN_Z"] is None


def test_session_classification_uses_dst_aware_market_clocks():
    assert market_session("2026-01-15T01:00:00+00:00") == "ASIA"
    assert market_session("2026-01-15T10:00:00+00:00") == "LONDON"
    assert market_session("2026-01-15T14:00:00+00:00") == "LONDON_NEW_YORK_OVERLAP"


def test_rejects_bad_ohlc_and_naive_timestamps():
    candles = _candles()
    candles[10]["high"] = candles[10]["low"] - 0.1
    with pytest.raises(ValueError, match="invalid high"):
        build_feature_timeline(candles)
    candles = _candles()
    candles[0]["timestamp"] = "2026-01-15T00:00:00"
    with pytest.raises(ValueError, match="timezone-aware"):
        build_feature_timeline(candles)


def test_weekends_are_not_mislabeled_as_active_sessions():
    assert market_session("2026-01-17T10:00:00+00:00") == "ROLLOVER_OR_QUIET"


def test_rejects_malformed_explicit_spread_values():
    candles = _candles()
    candles[-1]["spread_bps"] = float("nan")
    with pytest.raises(ValueError, match="invalid spread_bps"):
        build_feature_timeline(candles)


def test_bar_open_timestamps_are_shifted_to_close_before_session_and_feature_alignment():
    candles = _candles(40)
    timeline = build_feature_timeline(candles, timeframe="H1", timestamp_semantics="BAR_OPEN")
    raw = datetime.fromisoformat(candles[-1]["timestamp"])
    effective = datetime.fromisoformat(timeline[-1]["timestamp"])
    assert effective == raw + timedelta(hours=1)


def test_bar_open_semantics_require_known_timeframe():
    with pytest.raises(ValueError, match="supported timeframe"):
        build_feature_timeline(_candles(), timestamp_semantics="BAR_OPEN")
