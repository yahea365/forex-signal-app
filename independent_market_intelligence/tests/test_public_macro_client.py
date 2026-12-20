from fastapi.testclient import TestClient
import httpx
import pytest

from app.data.public_macro_client import (
    PublicMacroSourceError, fetch_ecb_reference_rates, parse_ecb_csv,
)


CSV = """KEY,FREQ,CURRENCY,DENOM,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE,OBS_STATUS
EXR.D.USD.EUR.SP00.A,D,USD,EUR,USD per EUR,SP00,A,2026-12-16,1.1712,A
EXR.D.USD.EUR.SP00.A,D,USD,EUR,USD per EUR,SP00,A,2026-12-17,1.1721,A
"""


def test_parse_ecb_csv_preserves_daily_reference_semantics_and_provenance():
    rows = parse_ecb_csv(
        CSV, series_id="EURUSD_REFERENCE",
        source_url="https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A",
        retrieved_at="2026-12-20T12:00:00Z",
    )
    assert len(rows) == 2
    assert rows[-1].value == 1.1721
    assert rows[-1].unit == "USD per EUR"
    assert rows[-1].observation_status == "A"


@pytest.mark.parametrize("body", [
    "wrong,columns\na,b",
    "TIME_PERIOD,OBS_VALUE\n2026-12-17,1.1\n2026-12-16,1.2",
    "TIME_PERIOD,OBS_VALUE\n2026-12-17,1.1\n2026-12-17,1.2",
    "TIME_PERIOD,OBS_VALUE\nnot-a-date,1.1",
    "TIME_PERIOD,OBS_VALUE\n2026-12-17,0",
    "TIME_PERIOD,OBS_VALUE\n2026-12-17,",
])
def test_ecb_parser_rejects_malformed_or_non_monotonic_data(body):
    with pytest.raises(PublicMacroSourceError):
        parse_ecb_csv(body, series_id="EURUSD_REFERENCE",
                       source_url="https://data-api.ecb.europa.eu/x",
                       retrieved_at="2026-12-20T12:00:00Z")


def test_ecb_client_returns_reference_observations_not_candles():
    def handler(request):
        assert request.url.host == "data-api.ecb.europa.eu"
        assert request.url.params["lastNObservations"] == "2"
        return httpx.Response(200, text=CSV)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = fetch_ecb_reference_rates(
        last_n=2, client=client, retrieved_at="2026-12-20T12:00:00Z"
    )
    assert result["instrument_type"] == "OFFICIAL_REFERENCE_RATE"
    assert result["trading_use"] == "PROHIBITED_REFERENCE_CONTEXT_ONLY"
    assert result["ohlc_available"] is False
    assert result["intraday_available"] is False
    assert result["observation_count"] == 2
    client.close()


def test_ecb_client_rejects_unapproved_series_and_unbounded_requests():
    with pytest.raises(PublicMacroSourceError):
        fetch_ecb_reference_rates("DXY", retrieved_at="2026-12-20T12:00:00Z")
    with pytest.raises(ValueError):
        fetch_ecb_reference_rates(last_n=501, retrieved_at="2026-12-20T12:00:00Z")


def test_ecb_http_failure_fails_closed():
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(503)))
    with pytest.raises(PublicMacroSourceError, match="HTTP 503"):
        fetch_ecb_reference_rates(client=client, retrieved_at="2026-12-20T12:00:00Z")
    client.close()


def test_ecb_public_reference_api_is_read_only_and_marks_no_trading(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "authorize", lambda authorization: None)
    monkeypatch.setattr(main, "fetch_ecb_reference_rates", lambda **kwargs: {
        "dataset_id": "ECB-EXR-D.USD.EUR.SP00.A",
        "series_id": "EURUSD_REFERENCE",
        "frequency": "DAILY",
        "instrument_type": "OFFICIAL_REFERENCE_RATE",
        "unit": "USD per EUR",
        "observations": [{"period": "2026-12-17", "value": 1.1721}],
        "observation_count": 1,
        "source": "ECB_SDMX",
        "source_url": "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A",
        "retrieved_at": kwargs["retrieved_at"],
        "trading_use": "PROHIBITED_REFERENCE_CONTEXT_ONLY",
        "ohlc_available": False,
        "intraday_available": False,
    })
    client = TestClient(main.app)
    response = client.get("/api/data/public-macro/ecb-reference?last_n=5")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["research_context_only"] is True
    assert result["signal_emission"] == "DISABLED"
    assert result["trading"] == "DISABLED"
    assert result["promotion"] == "FORBIDDEN"
    assert result["ohlc_available"] is False


def test_ecb_public_reference_api_maps_provider_failure_to_502(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "authorize", lambda authorization: None)
    monkeypatch.setattr(main, "fetch_ecb_reference_rates",
        lambda **kwargs: (_ for _ in ()).throw(PublicMacroSourceError("ECB unavailable")))
    client = TestClient(main.app)
    response = client.get("/api/data/public-macro/ecb-reference")
    assert response.status_code == 502
    assert "ECB unavailable" in response.text
