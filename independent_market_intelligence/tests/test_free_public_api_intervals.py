from __future__ import annotations

from app.data import free_public_api as api
import inspect


def test_yahoo_history_endpoint_forwards_selected_interval(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "_authorize", lambda token: None)
    monkeypatch.setattr(api, "_run", lambda fn, *args, **kwargs: calls.append((fn, args, kwargs)) or {
        "symbol": args[0], "interval": args[1], "provider_id": "TEST_PUBLIC_YAHOO"
    })
    result = api.yahoo_history(symbol="EURUSD", timeframe="M15", authorization="token")
    assert result["symbol"] == "EURUSD"
    assert result["interval"] == "M15"
    assert calls[0][1] == ("EURUSD", "M15")


def test_yahoo_history_endpoint_defaults_to_daily_interval(monkeypatch):
    monkeypatch.setattr(api, "_authorize", lambda token: None)
    monkeypatch.setattr(api, "_run", lambda fn, *args, **kwargs: {"interval": args[1]})
    default = inspect.signature(api.yahoo_history).parameters["timeframe"].default
    assert default.default == "D1"
    assert api.yahoo_history(symbol="DXY", timeframe="D1", authorization="token")["interval"] == "D1"

def test_biquote_chart_endpoint_allows_historical_bars_without_relaxing_signal_default(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "_authorize", lambda token: None)

    def fake_snapshot(symbol, timeframe, *, client=None, require_fresh=True):
        calls.append((symbol, timeframe, require_fresh))
        return {
            "source": "BIQUOTE_PUBLIC_MT5_FEED",
            "provider_dataset_id": f"BIQUOTE:{symbol}:{timeframe}",
            "symbol": symbol,
            "timeframe": timeframe,
            "source_timestamp": "2026-12-27T18:00:00+00:00",
            "snapshot_id": "test-snapshot",
            "candles": [{"timestamp": "2026-12-24T00:00:00+00:00",
                         "open": 1.1, "high": 1.2, "low": 1.0, "close": 1.15}] * 120,
        }

    monkeypatch.setattr(api, "fetch_biquote_snapshot", fake_snapshot)
    result = api.biquote_ohlc(symbol="EURUSD", timeframe="M15", authorization="token")

    assert calls == [("EURUSD", "M15", False)]
    assert result["count"] == 120
    assert result["provider_id"] == "BIQUOTE_PUBLIC_MT5_FEED"

