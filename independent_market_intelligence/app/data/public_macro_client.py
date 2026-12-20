"""Read-only public ECB reference-rate observations (not executable FX prices)."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from app.data.egress_policy import validate_https_provider_target


ECB_HOST = "data-api.ecb.europa.eu"
ECB_BASE_URL = f"https://{ECB_HOST}/service"
ALLOWED_SERIES = {
    # Daily ECB reference rate: USD per EUR. Not a bid/ask quote or intraday feed.
    "EURUSD_REFERENCE": ("EXR", "D.USD.EUR.SP00.A", "USD per EUR"),
}


class PublicMacroSourceError(ValueError):
    """Public macro source returned incomplete, malformed or unexpected data."""


@dataclass(frozen=True)
class PublicMacroObservation:
    series_id: str
    period: str
    value: float
    unit: str
    source: str = "ECB_SD​​MX".replace("\u200b", "")
    source_url: str = ""
    retrieved_at: str = ""
    observation_status: str | None = None


def parse_ecb_csv(
    body: str, *, series_id: str, source_url: str, retrieved_at: str,
) -> list[PublicMacroObservation]:
    if series_id not in ALLOWED_SERIES:
        raise PublicMacroSourceError("ECB series is not on the explicit allowlist")
    _, _, unit = ALLOWED_SERIES[series_id]
    try:
        reader = csv.DictReader(io.StringIO(body))
        required = {"TIME_PERIOD", "OBS_VALUE"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise PublicMacroSourceError("ECB CSV is missing TIME_PERIOD or OBS_VALUE")
        observations = []
        previous: date | None = None
        for row in reader:
            period = (row.get("TIME_PERIOD") or "").strip()
            raw_value = (row.get("OBS_VALUE") or "").strip()
            if not period and not raw_value:
                continue
            try:
                parsed_date = date.fromisoformat(period)
                value = float(raw_value)
            except (TypeError, ValueError) as exc:
                raise PublicMacroSourceError("ECB observation has invalid date or numeric value") from exc
            if value <= 0:
                raise PublicMacroSourceError("ECB reference rate must be positive")
            if previous is not None and parsed_date <= previous:
                raise PublicMacroSourceError("ECB observations must be strictly chronological without duplicates")
            previous = parsed_date
            observations.append(PublicMacroObservation(
                series_id=series_id,
                period=period,
                value=value,
                unit=unit,
                source_url=source_url,
                retrieved_at=retrieved_at,
                observation_status=(row.get("OBS_STATUS") or None),
            ))
        if not observations:
            raise PublicMacroSourceError("ECB response contains no usable observations")
        return observations
    except csv.Error as exc:
        raise PublicMacroSourceError("ECB response is not valid CSV") from exc


def fetch_ecb_reference_rates(
    series_id: str = "EURUSD_REFERENCE",
    *,
    last_n: int = 30,
    client: httpx.Client | None = None,
    retrieved_at: str,
) -> dict[str, Any]:
    """Fetch daily public reference rates; deliberately never returns OHLC candles."""
    if series_id not in ALLOWED_SERIES:
        raise PublicMacroSourceError("ECB series is not on the explicit allowlist")
    if not isinstance(last_n, int) or not 1 <= last_n <= 500:
        raise ValueError("last_n must be an integer between 1 and 500")
    validate_https_provider_target(ECB_BASE_URL, (ECB_HOST,), label="ECB public macro source")
    flow, key, _ = ALLOWED_SERIES[series_id]
    url = f"{ECB_BASE_URL}/data/{flow}/{key}"
    owned_client = client is None
    http = client or httpx.Client(timeout=20.0, follow_redirects=False)
    try:
        response = http.get(
            url,
            params={"lastNObservations": last_n},
            headers={"Accept": "text/csv"},
        )
        response.raise_for_status()
        observations = parse_ecb_csv(
            response.text,
            series_id=series_id,
            source_url=str(response.url),
            retrieved_at=retrieved_at,
        )
        return {
            "dataset_id": f"ECB-{flow}-{key}",
            "series_id": series_id,
            "frequency": "DAILY",
            "instrument_type": "OFFICIAL_REFERENCE_RATE",
            "unit": ALLOWED_SERIES[series_id][2],
            "observations": [item.__dict__ for item in observations],
            "observation_count": len(observations),
            "source": "ECB_SDMX",
            "source_url": str(response.url),
            "retrieved_at": retrieved_at,
            "trading_use": "PROHIBITED_REFERENCE_CONTEXT_ONLY",
            "ohlc_available": False,
            "intraday_available": False,
        }
    except httpx.HTTPStatusError as exc:
        raise PublicMacroSourceError(f"ECB returned HTTP {exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise PublicMacroSourceError("ECB request failed; no synthetic or cached-as-live fallback") from exc
    finally:
        if owned_client:
            http.close()
