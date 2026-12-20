from types import SimpleNamespace

from app.research.market_imaging import scan_market_snapshot
from app.research.decision_council import ChiefDecisionEngineer


def _snapshot(with_volume=False):
    candles = []
    for i in range(150):
        close = 1.1 + i * 0.0001
        candle = {
            "timestamp": i + 1,
            "open": close - 0.00002,
            "high": close + 0.00005,
            "low": close - 0.00005,
            "close": close,
        }
        if with_volume:
            candle["volume"] = 100 + i
        candles.append(candle)
    return SimpleNamespace(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="licensed-provider",
        source_timestamp="2026-01-01T12:30:00+00:00",
        snapshot_id="imaging-test-snapshot",
        validate=lambda: None,
    )


def test_market_imaging_scans_candle_anatomy_trend_volatility_and_structure():
    result = scan_market_snapshot(_snapshot(with_volume=True))
    assert result["scanner_id"] == "IMI-CANDLE-IMAGING-001"
    assert result["status"] == "COMPLETED"
    assert result["bars_scanned"] == 150
    assert result["candle_anatomy"]["body_to_range"] > 0
    assert result["trend_and_momentum"]["ema_alignment"] == "BULLISH"
    assert "5" in result["trend_and_momentum"]["momentum_bps_by_window"]
    assert result["volatility_and_range"]["atr14"] > 0
    assert result["volume"]["available"] is True
    assert result["data_coverage"]["cross_timeframe"] == "NOT_SCANNED_SINGLE_SNAPSHOT_ONLY"
    assert result["signal_emission"] == "DISABLED"


def test_market_imaging_marks_missing_volume_and_never_invents_it():
    result = scan_market_snapshot(_snapshot())
    assert result["volume"]["available"] is False
    assert result["volume"]["diagnostics"] is None
    assert result["data_coverage"]["volume"] == "NOT_PROVIDED_OR_INVALID"


def test_chief_decision_includes_imaging_report_without_bypassing_scientific_gates():
    result = ChiefDecisionEngineer().decide(_snapshot())
    assert result["market_scan"]["status"] == "COMPLETED"
    assert result["market_scan"]["snapshot_id"] == "imaging-test-snapshot"
    assert result["multi_timeframe_scan"]["status"] == "COMPLETED"
    assert all(len(lane["diagnostic_scanners"]) == 6 for lane in result["family_lanes"].values())
    assert all(lane["multi_timeframe_context"]["scanner_id"] == "IMI-MULTI-TIMEFRAME-001"
               for lane in result["family_lanes"].values())
    assert result["production_execution"] == "DISABLED"
    assert result["final_count"] == 0
