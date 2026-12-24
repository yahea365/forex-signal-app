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
