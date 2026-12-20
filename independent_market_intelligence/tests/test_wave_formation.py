from datetime import datetime, timezone, timedelta

import pytest

from app.research.wave_formation import analyze_wave_formation


def snapshot_from_closes(closes):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index, close in enumerate(closes):
        opening = closes[index - 1] if index else close
        candles.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "open": opening,
            "high": max(opening, close) * 1.001,
            "low": min(opening, close) * 0.999,
            "close": close,
            "volume": 100 + index,
        })
    return {
        "snapshot_id": "wave-test-1",
        "symbol": "EURUSD",
        "timeframe": "M5",
        "source_timestamp": candles[-1]["timestamp"],
        "candles": candles,
    }


def test_wave_anatomy_describes_impulse_without_emitting_signal():
    closes = [1.0 + index * 0.001 for index in range(80)]
    result = analyze_wave_formation(snapshot_from_closes(closes))
    assert result["inference"]["phase"] in {\n        "DIRECTIONAL_IMPULSE_CANDIDATE", "CONTINUATION_BREAKOUT_WATCH"\n    }
    assert result["observed"]["recent_direction"] == "UP"
    assert result["observed"]["volume_context"] == "VOLUME_NEAR_BASELINE"
    assert result["epistemic_status"]["future_data_used"] is False
    assert result["signal_emission"] == "DISABLED"
    assert result["production_promotion"] == "FORBIDDEN"


def test_wave_anatomy_marks_counter_wave_and_breakout_as_watch_only():
    closes = [1.0 + index * 0.001 for index in range(60)]
    closes.extend([closes[-1] - index * 0.003 for index in range(1, 21)])
    result = analyze_wave_formation(snapshot_from_closes(closes))
    assert result["inference"]["phase"] in {
        "CORRECTION_WATCH", "DEEP_COUNTER_WAVE_WATCH",
        "REVERSAL_BREAKOUT_WATCH",
    }
    assert result["inference"]["reversal_evidence"] or result["inference"]["phase"] != "REVERSAL_BREAKOUT_WATCH"


def test_wave_anatomy_rejects_short_or_malformed_snapshots():
    with pytest.raises(ValueError, match="at least 60 candles"):
        analyze_wave_formation(snapshot_from_closes([1.0 + i * 0.001 for i in range(20)]))
    snapshot = snapshot_from_closes([1.0 + i * 0.001 for i in range(80)])
    snapshot["candles"][10]["high"] = 0.5
    with pytest.raises(ValueError, match="invalid OHLC geometry"):
        analyze_wave_formation(snapshot)


def test_wave_anatomy_rejects_non_monotonic_or_naive_timestamps():
    snapshot = snapshot_from_closes([1.0 + i * 0.001 for i in range(80)])
    snapshot["candles"][30]["timestamp"] = snapshot["candles"][29]["timestamp"]
    with pytest.raises(ValueError, match="strictly increasing"):
        analyze_wave_formation(snapshot)
    snapshot = snapshot_from_closes([1.0 + i * 0.001 for i in range(80)])
    snapshot["candles"][30]["timestamp"] = "2026-01-01T01:00:00"
    with pytest.raises(ValueError, match="timezone-aware"):
        analyze_wave_formation(snapshot)


def test_wave_anatomy_rejects_invalid_window_and_volume():
    snapshot = snapshot_from_closes([1.0 + i * 0.001 for i in range(80)])
    with pytest.raises(ValueError, match="window"):
        analyze_wave_formation(snapshot, window=5)
    snapshot["candles"][40]["volume"] = -1
    with pytest.raises(ValueError, match="volume"):
        analyze_wave_formation(snapshot)
