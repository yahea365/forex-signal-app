import json
import httpx
import pytest

from app.data.provider_client import (
    ProviderConfig, ProviderContractError, ProviderNotConfigured,
    fetch_provider_snapshot, validate_provider_payload,
)


def config():
    return ProviderConfig(
        base_url="https://feed.example.test",
        token="secret-test-token",
        provider_id="trusted-feed",
        license_reference="license-2026-v1",
        dataset_id="EURUSD-M5-v1",
        allowed_hosts=("feed.example.test",),
    )


def payload():
    from datetime import datetime, timezone, timedelta
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candles = []
    for i in range(120):
        price = 1.1 + i * 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": price, "high": price + 0.0001,
            "low": price - 0.0001, "close": price + 0.00002,
        })
    return {
        "provider_id": "trusted-feed",
        "dataset_id": "EURUSD-M5-v1",
        "license_reference": "license-2026-v1",
        "snapshot_id": "snapshot-eurusd-m5-001",
        "source_timestamp": (start + timedelta(minutes=5*120)).isoformat(),
        "symbol": "EURUSD", "timeframe": "M5", "candles": candles,
    }


def test_provider_payload_contract_accepts_verified_metadata_and_real_candles():
    result = validate_provider_payload(payload(), config=config(),
                                       symbol="EURUSD", timeframe="M5")
    assert result["source"] == "trusted-feed"
    assert result["source_license_ref"] == "license-2026-v1"
    assert result["provider_dataset_id"] == "EURUSD-M5-v1"
    assert len(result["candles"]) == 120


@pytest.mark.parametrize("field,value", [
    ("provider_id", "other-feed"),
    ("dataset_id", "different-dataset"),
    ("license_reference", "wrong-license"),
    ("symbol", "GBPUSD"),
    ("timeframe", "H1"),
])
def test_provider_metadata_mismatch_fails_closed(field, value):
    body = payload()
    body[field] = value
    with pytest.raises(ProviderContractError):
        validate_provider_payload(body, config=config(),
                                  symbol="EURUSD", timeframe="M5")


def test_provider_never_accepts_missing_or_invalid_candle_history():
    body = payload()
    body["candles"] = body["candles"][:119]
    with pytest.raises(ProviderContractError, match="120"):
        validate_provider_payload(body, config=config(),
                                  symbol="EURUSD", timeframe="M5")
    body = payload()
    body["candles"][10]["high"] = body["candles"][10]["low"] - 0.1
    with pytest.raises(ProviderContractError, match="OHLC"):
        validate_provider_payload(body, config=config(),
                                  symbol="EURUSD", timeframe="M5")


def test_provider_fetch_uses_https_bearer_and_requested_symbol_timeframe():
    seen = {}
    def handler(request):
        seen["url"] = str(request.url)
        seen["authorization"] = request.headers.get("Authorization")
        return httpx.Response(200, json=payload())
    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = fetch_provider_snapshot("eurusd", "m5", config=config(), client=client)
    assert result["symbol"] == "EURUSD"
    assert "symbol=EURUSD" in seen["url"]
    assert "timeframe=M5" in seen["url"]
    assert seen["authorization"] == "Bearer secret-test-token"
    client.close()


def test_provider_http_error_does_not_fallback_to_synthetic_data():
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(503, json={"error": "down"})))
    with pytest.raises(ProviderContractError, match="HTTP 503"):
        fetch_provider_snapshot("EURUSD", "M5", config=config(), client=client)
    client.close()


def test_provider_configuration_is_required_and_https_only(monkeypatch):
    for key in ("IMI_MARKET_DATA_URL", "IMI_MARKET_DATA_TOKEN", "IMI_PROVIDER_ID",
                "IMI_PROVIDER_LICENSE_REF", "IMI_PROVIDER_DATASET_ID", "IMI_ALLOWED_PROVIDER_HOSTS"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ProviderNotConfigured):
        ProviderConfig.from_env()
    monkeypatch.setenv("IMI_MARKET_DATA_URL", "http://feed.example.test")
    monkeypatch.setenv("IMI_MARKET_DATA_TOKEN", "token")
    monkeypatch.setenv("IMI_PROVIDER_ID", "feed")
    monkeypatch.setenv("IMI_PROVIDER_LICENSE_REF", "license")
    monkeypatch.setenv("IMI_PROVIDER_DATASET_ID", "dataset")
    monkeypatch.setenv("IMI_ALLOWED_PROVIDER_HOSTS", "feed.example.test")
    with pytest.raises(ProviderNotConfigured, match="HTTPS"):
        ProviderConfig.from_env()


@pytest.mark.parametrize("url", [
    "https://user:pass@feed.example.test",
    "https://feed.example.test?token=secret",
    "https://feed.example.test#fragment",
    "https:///missing-host",
    "https://feed.example.test:invalid",
])
def test_provider_configuration_rejects_credentials_and_ambiguous_urls(monkeypatch, url):
    monkeypatch.setenv("IMI_MARKET_DATA_URL", url)
    monkeypatch.setenv("IMI_MARKET_DATA_TOKEN", "token")
    monkeypatch.setenv("IMI_PROVIDER_ID", "feed")
    monkeypatch.setenv("IMI_PROVIDER_LICENSE_REF", "license")
    monkeypatch.setenv("IMI_PROVIDER_DATASET_ID", "dataset")
    monkeypatch.setenv("IMI_ALLOWED_PROVIDER_HOSTS", "feed.example.test")
    with pytest.raises(ProviderNotConfigured):
        ProviderConfig.from_env()



def test_provider_egress_requires_exact_public_host_and_origin_only():
    from app.data.egress_policy import validate_https_provider_target
    with pytest.raises(ValueError, match="allowlist"):
        validate_https_provider_target("https://other.example.test", ("feed.example.test",),
                                       label="Market-data provider")
    with pytest.raises(ValueError, match="non-public"):
        validate_https_provider_target("https://127.0.0.1", ("127.0.0.1",),
                                       label="Market-data provider")
    with pytest.raises(ValueError, match="standard HTTPS port"):
        validate_https_provider_target("https://feed.example.test:8443", ("feed.example.test",),
                                       label="Market-data provider")
    with pytest.raises(ValueError, match="path prefix"):
        validate_https_provider_target("https://feed.example.test/api", ("feed.example.test",),
                                       label="Market-data provider")


def test_yahoo_personal_research_provider_builds_immutable_verified_snapshot(monkeypatch):
    from app.data.provider_client import fetch_yahoo_snapshot
    from app.data import free_public_adapters

    candles = []
    from datetime import datetime, timezone, timedelta
    start = datetime(2026, 12, 22, tzinfo=timezone.utc)
    for i in range(120):
        price = 1.10 + i * 0.00001
        candles.append({"timestamp": (start + timedelta(minutes=5*i)).isoformat(),
                        "open": price, "high": price + 0.0001,
                        "low": price - 0.0001, "close": price + 0.00002})
    monkeypatch.setattr(free_public_adapters, "fetch_yahoo_daily_history",
        lambda symbol, timeframe, client=None: {
            "provider_id": "YAHOO_FINANCE_CHART_PUBLIC_RESEARCH",
            "dataset_id": "YAHOO:EURUSD=X:5m:5d",
            "symbol": symbol, "interval": timeframe, "candles": candles,
        })
    result = fetch_yahoo_snapshot("EURUSD", "M5")
    assert result["source"] == "YAHOO_FINANCE_CHART_PUBLIC_RESEARCH"
    assert result["source_license_ref"] == "YAHOO_FINANCE_PERSONAL_RESEARCH_ONLY_NO_REDISTRIBUTION"
    assert result["provider_dataset_id"] == "YAHOO:EURUSD=X:5m:5d"
    assert result["snapshot_id"].startswith("yahoo-")
    assert len(result["candles"]) == 120


def test_biquote_ohlc_builds_sorted_snapshot_from_closed_non_backfilled_bars():
    from datetime import datetime, timezone, timedelta
    from app.data.provider_client import fetch_biquote_snapshot

    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    bars = []
    for i in reversed(range(125)):
        stamp = now - timedelta(minutes=5 * (i + 1))
        price = 1.08 + (124 - i) * 0.00001
        bars.append({
            "openTime": stamp.isoformat().replace("+00:00", "Z"),
            "open": price, "high": price + 0.0002,
            "low": price - 0.0002, "close": price + 0.00005,
            "isOpen": False, "backfilled": False,
        })
    # The provider prepends the current forming bar; it must never enter a signal snapshot.
    bars.insert(0, {
        "openTime": now.isoformat().replace("+00:00", "Z"),
        "open": 1.09, "high": 1.091, "low": 1.089, "close": 1.09,
        "isOpen": True,
    })
    bars.insert(3, {
        "openTime": (now - timedelta(minutes=5 * 4)).isoformat().replace("+00:00", "Z"),
        "open": 1.09, "high": 1.091, "low": 1.089, "close": 1.09,
        "isOpen": False, "backfilled": True,
    })
    seen = {}
    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"symbol": "EURUSD", "interval": "5m", "bars": bars})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = fetch_biquote_snapshot("eurusd", "m5", client=client, now=now)
    result_again = fetch_biquote_snapshot(
        "eurusd", "m5", client=client, now=now + timedelta(seconds=30)
    )
    client.close()

    # Retrieval time is part of the immutable snapshot identity. The same
    # closed candles fetched later must not collide with a different payload.
    assert result_again["snapshot_id"] != result["snapshot_id"]
    assert result_again["source_timestamp"] != result["source_timestamp"]
    assert result["source"] == "BIQUOTE_PUBLIC_MT5_FEED"
    assert result["timeframe"] == "M5"
    assert len(result["candles"]) == 125
    assert result["candles"][0]["timestamp"] < result["candles"][-1]["timestamp"]
    assert "interval=5m" in seen["url"]
    assert "isOpen" not in result["candles"][-1]
    assert "backfilled" not in result["candles"][-1]


def test_biquote_chart_history_allows_stale_closed_market_bars_but_signals_do_not():
    from datetime import datetime, timezone, timedelta
    from app.data.provider_client import fetch_biquote_snapshot, ProviderNotConfigured

    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    bars = []
    for i in reversed(range(125)):
        stamp = now - timedelta(days=2, minutes=5 * (i + 1))
        price = 1.08 + (124 - i) * 0.00001
        bars.append({
            "openTime": stamp.isoformat().replace("+00:00", "Z"),
            "open": price, "high": price + 0.0002,
            "low": price - 0.0002, "close": price + 0.00005,
            "isOpen": False, "backfilled": False,
        })

    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"symbol": "EURUSD", "interval": "5m", "bars": bars})
    ))
    chart = fetch_biquote_snapshot("EURUSD", "M5", client=client, now=now, require_fresh=False)
    assert len(chart["candles"]) == 125
    assert chart["source"] == "BIQUOTE_PUBLIC_MT5_FEED"
    with pytest.raises(ProviderNotConfigured, match="stale"):
        fetch_biquote_snapshot("EURUSD", "M5", client=client, now=now, require_fresh=True)
    client.close()


def test_biquote_ohlc_fails_closed_for_insufficient_or_wrong_interval():
    from datetime import datetime, timezone
    from app.data.provider_client import fetch_biquote_snapshot, ProviderNotConfigured, ProviderContractError

    now = datetime.now(timezone.utc)
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"symbol": "EURUSD", "interval": "5m", "bars": []})
    ))
    with pytest.raises(ProviderNotConfigured, match="120"):
        fetch_biquote_snapshot("EURUSD", "M5", client=client, now=now)
    client.close()

    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"symbol": "EURUSD", "interval": "1h", "bars": []})
    ))
    with pytest.raises(ProviderContractError, match="interval"):
        fetch_biquote_snapshot("EURUSD", "M5", client=client, now=now)
    client.close()


def test_biquote_is_the_default_signal_candle_provider(monkeypatch):
    from app.data.provider_client import fetch_provider_snapshot

    monkeypatch.delenv("IMI_MARKET_DATA_PROVIDER", raising=False)
    monkeypatch.setattr("app.data.provider_client.fetch_biquote_snapshot",
                        lambda symbol, timeframe, client=None: {
                            "symbol": symbol, "timeframe": timeframe, "source": "BIQUOTE_PUBLIC_MT5_FEED"
                        })
    result = fetch_provider_snapshot("EURUSD", "M5")
    assert result["source"] == "BIQUOTE_PUBLIC_MT5_FEED"
