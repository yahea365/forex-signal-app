from types import SimpleNamespace

from app.research.scanner_suite import run_specialist_scanners


def _snapshot(count=150):
    candles = []
    for i in range(count):
        close = 1.1 + i * 0.0001 + (i % 7) * 0.000003
        candles.append({
            "timestamp": i + 1,
            "open": close - 0.00002,
            "high": close + 0.00005,
            "low": close - 0.00005,
            "close": close,
            "volume": 100 + i,
        })
    return SimpleNamespace(
        symbol="EURUSD", timeframe="M5", candles=tuple(candles),
        source="licensed-provider",
        source_timestamp="2026-01-01T12:30:00+00:00",
        snapshot_id="specialist-suite-test",
        validate=lambda: None,
    )


def test_specialist_scanner_suite_runs_independent_sciences_and_preserves_partial_status():
    result = run_specialist_scanners(_snapshot())
    assert result["suite_id"] == "IMI-SPECIALIST-SCANNER-SUITE-001"
    assert result["scanner_count"] == 6
    assert "IMI-CANDLE-IMAGING-001" in result["completed_scanners"]
    assert "IMI-WAVE-ANATOMY-001" in result["completed_scanners"]
    assert "IMI-SPECTRAL-001" in result["completed_scanners"]
    assert "IMI-CHANGEPOINT-001" in result["completed_scanners"]
    assert "IMI-GARCH-VOLATILITY-001" in result["completed_scanners"]
    assert "IMI-STATE-SPACE-001" in result["completed_scanners"]
    assert result["signal_emission"] == "DISABLED"
    assert result["decision_authority"] == "CHIEF_DECISION_ENGINEER_ONLY"


def test_specialist_scanner_suite_keeps_scanner_available_when_wave_needs_more_bars():
    result = run_specialist_scanners(_snapshot(count=40))
    assert "IMI-CANDLE-IMAGING-001" in result["completed_scanners"]
    assert "IMI-WAVE-ANATOMY-001" in result["unavailable_scanners"]
    assert "IMI-CHANGEPOINT-001" in result["unavailable_scanners"]
    assert result["suite_status"] == "PARTIAL"
    assert result["signal_emission"] == "DISABLED"

def test_scanner_runtime_failure_does_not_abort_other_independent_scanners(monkeypatch):
    import app.research.scanner_suite as suite

    def fail_runtime(_snapshot):
        raise RuntimeError("simulated numerical backend failure")

    monkeypatch.setattr(suite, "scan_market_snapshot", fail_runtime)
    result = run_specialist_scanners(_snapshot())
    failed = next(item for item in result["scanners"]
                  if item["scanner_id"] == "IMI-CANDLE-IMAGING-001")
    assert failed["status"] == "SCANNER_ERROR"
    assert failed["error_type"] == "RuntimeError"
    assert "IMI-WAVE-ANATOMY-001" in result["completed_scanners"]
    assert result["suite_status"] == "PARTIAL"


def test_change_point_scanner_uses_documented_bounded_recent_window(monkeypatch):
    import app.research.scanner_suite as suite

    captured = {}

    def record(values):
        captured["values"] = list(values)
        return {"status": "RESEARCH_ONLY"}

    monkeypatch.setattr(suite, "scan_market_snapshot", lambda snapshot: {"status": "ok"})
    monkeypatch.setattr(suite, "analyze_wave_formation", lambda snapshot: {"status": "ok"})
    monkeypatch.setattr(suite, "signal_processing_diagnostics", lambda values: {"status": "ok"})
    monkeypatch.setattr(suite, "bayesian_online_changepoint", record)
    monkeypatch.setattr(suite, "fit_garch11", lambda values: {"status": "ok"})
    monkeypatch.setattr(suite, "fit_local_level_kalman", lambda values: {"status": "ok"})

    result = run_specialist_scanners(_snapshot(count=7000))

    closes = [1.1 + i * 0.0001 + (i % 7) * 0.000003 for i in range(7000)]
    expected_returns = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
    assert len(captured["values"]) == suite.CHANGEPOINT_MAX_OBSERVATIONS
    assert captured["values"] == expected_returns[-suite.CHANGEPOINT_MAX_OBSERVATIONS:]
    window = result["analysis_windows"]["change_point"]
    assert window["policy"] == "MOST_RECENT_ORDERED_RETURNS"
    assert window["observations"] == suite.CHANGEPOINT_MAX_OBSERVATIONS

def test_specialist_scanners_bound_large_intraday_analysis_windows(monkeypatch):
    import app.research.scanner_suite as suite

    captured = {}

    def record_snapshot(snapshot):
        captured["bars"] = len(snapshot.candles)
        return {"status": "ok"}

    def record_candles(snapshot):
        captured["wave_bars"] = len(snapshot["candles"])
        return {"status": "ok"}

    def record_values(values):
        captured.setdefault("series_lengths", []).append(len(list(values)))
        return {"status": "ok"}

    monkeypatch.setattr(suite, "scan_market_snapshot", record_snapshot)
    monkeypatch.setattr(suite, "analyze_wave_formation", record_candles)
    monkeypatch.setattr(suite, "signal_processing_diagnostics", record_values)
    monkeypatch.setattr(suite, "bayesian_online_changepoint", record_values)
    monkeypatch.setattr(suite, "fit_garch11", record_values)
    monkeypatch.setattr(suite, "fit_local_level_kalman", record_values)

    result = run_specialist_scanners(_snapshot(count=7000))

    assert captured["bars"] == suite.MAX_SCANNER_BARS
    assert captured["wave_bars"] == suite.MAX_SCANNER_BARS
    assert result["analysis_windows"]["source_snapshot_bars"] == 7000
    assert result["analysis_windows"]["scanner_analysis_bars"] == suite.MAX_SCANNER_BARS
    assert result["analysis_windows"]["scanner_window_policy"] == "MOST_RECENT_ORDERED_CANDLES"
    assert result["signal_emission"] == "DISABLED"

