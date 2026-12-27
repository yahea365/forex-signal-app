"""Configured HTTPS market-data provider adapter; never synthesizes candles."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

from app.data.snapshot_registry import SnapshotRegistry
from app.data.egress_policy import validate_https_provider_target


class ProviderNotConfigured(RuntimeError):
    pass


class ProviderContractError(ValueError):
    pass


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    token: str
    provider_id: str
    license_reference: str
    dataset_id: str
    allowed_hosts: tuple[str, ...]
    timeout_seconds: float = 20.0

    @classmethod
    def from_env(cls) -> "ProviderConfig":
        values = {
            "IMI_MARKET_DATA_URL": os.getenv("IMI_MARKET_DATA_URL", "").strip(),
            "IMI_MARKET_DATA_TOKEN": os.getenv("IMI_MARKET_DATA_TOKEN", "").strip(),
            "IMI_PROVIDER_ID": os.getenv("IMI_PROVIDER_ID", "").strip(),
            "IMI_PROVIDER_LICENSE_REF": os.getenv("IMI_PROVIDER_LICENSE_REF", "").strip(),
            "IMI_PROVIDER_DATASET_ID": os.getenv("IMI_PROVIDER_DATASET_ID", "").strip(),
            "IMI_ALLOWED_PROVIDER_HOSTS": os.getenv("IMI_ALLOWED_PROVIDER_HOSTS", "").strip(),
        }
        missing = [key for key, value in values.items() if not value]
        if missing:
            raise ProviderNotConfigured("Market-data provider configuration is incomplete: " + ", ".join(missing))
        allowed_hosts = tuple(item.strip() for item in values["IMI_ALLOWED_PROVIDER_HOSTS"].split(",") if item.strip())
        try:
            validate_https_provider_target(
                values["IMI_MARKET_DATA_URL"], allowed_hosts, label="Market-data provider")
        except ValueError as exc:
            raise ProviderNotConfigured(str(exc)) from exc
        return cls(
            base_url=values["IMI_MARKET_DATA_URL"].rstrip("/"),
            token=values["IMI_MARKET_DATA_TOKEN"],
            provider_id=values["IMI_PROVIDER_ID"],
            license_reference=values["IMI_PROVIDER_LICENSE_REF"],
            dataset_id=values["IMI_PROVIDER_DATASET_ID"],
            allowed_hosts=allowed_hosts,
        )


def validate_provider_payload(
    payload: Any, *, config: ProviderConfig, symbol: str, timeframe: str,
) -> dict:
    if not isinstance(payload, dict):
        raise ProviderContractError("Provider response must be a JSON object")
    required = ("provider_id", "dataset_id", "license_reference", "snapshot_id",
                "source_timestamp", "symbol", "timeframe", "candles")
    if any(not payload.get(key) for key in required):
        raise ProviderContractError("Provider response is missing required provenance or candle fields")
    if payload["provider_id"] != config.provider_id:
        raise ProviderContractError("Provider identity does not match server configuration")
    if payload["dataset_id"] != config.dataset_id:
        raise ProviderContractError("Dataset identity does not match server configuration")
    if payload["license_reference"] != config.license_reference:
        raise ProviderContractError("Provider license reference does not match server configuration")
    if str(payload["symbol"]).upper() != symbol.upper():
        raise ProviderContractError("Provider returned a different symbol than requested")
    if str(payload["timeframe"]).upper() != timeframe.upper():
        raise ProviderContractError("Provider returned a different timeframe than requested")

    snapshot = {
        "snapshot_id": str(payload["snapshot_id"]),
        "symbol": str(payload["symbol"]),
        "timeframe": str(payload["timeframe"]),
        "source": config.provider_id,
        "source_timestamp": payload["source_timestamp"],
        "source_license_ref": payload["license_reference"],
        "provider_dataset_id": payload["dataset_id"],
        "candles": payload["candles"],
    }
    try:
        SnapshotRegistry.normalize_and_validate(snapshot)
    except (ValueError, TypeError) as exc:
        raise ProviderContractError(f"Provider candle contract failed: {exc}") from exc
    return snapshot


def fetch_provider_snapshot(
    symbol: str,
    timeframe: str,
    *,
    config: ProviderConfig | None = None,
    client: httpx.Client | None = None,
) -> dict:
    """Fetch only from configured licensed HTTPS provider and validate its payload."""
    default_provider = "generic" if config is not None else "biquote"
    selected_provider = os.getenv("IMI_MARKET_DATA_PROVIDER", default_provider).strip().lower()
    if selected_provider == "biquote":
        return fetch_biquote_snapshot(symbol, timeframe, client=client)
    if selected_provider == "yahoo":
        return fetch_yahoo_snapshot(symbol, timeframe, client=client)
    if selected_provider == "stooq":
        from app.data.free_public_adapters import fetch_stooq_snapshot, FreeSourceUnavailable
        try:
            payload = fetch_stooq_snapshot(symbol, timeframe, env=os.environ, client=client)
            config = ProviderConfig(
                base_url="https://stooq.com", token="free-public-access",
                provider_id=payload["provider_id"], license_reference=payload["license_reference"],
                dataset_id=payload["dataset_id"], allowed_hosts=("stooq.com",),
            )
            return validate_provider_payload(payload, config=config, symbol=symbol, timeframe=timeframe)
        except FreeSourceUnavailable as exc:
            raise ProviderNotConfigured(str(exc)) from exc
    config = config or ProviderConfig.from_env()
    try:
        validate_https_provider_target(config.base_url, config.allowed_hosts, label="Market-data provider")
    except ValueError as exc:
        raise ProviderNotConfigured(str(exc)) from exc
    symbol = symbol.strip().upper()
    timeframe = timeframe.strip().upper()
    if not symbol or not timeframe:
        raise ValueError("symbol and timeframe are required")
    owned_client = client is None
    http = client or httpx.Client(timeout=config.timeout_seconds, follow_redirects=False)
    try:
        response = http.get(
            f"{config.base_url}/v1/candles/snapshot",
            params={"symbol": symbol, "timeframe": timeframe},
            headers={"Authorization": f"Bearer {config.token}",
                     "Accept": "application/json"},
        )
        response.raise_for_status()
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderContractError("Provider response is not valid JSON") from exc
        return validate_provider_payload(payload, config=config,
                                         symbol=symbol, timeframe=timeframe)
    except httpx.HTTPStatusError as exc:
        raise ProviderContractError(f"Market-data provider returned HTTP {exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise ProviderContractError("Market-data provider request failed; no fallback or synthetic candles used") from exc
    finally:
        if owned_client:
            http.close()


def fetch_biquote_snapshot(
    symbol: str,
    timeframe: str,
    *,
    client: httpx.Client | None = None,
    now=None,
    require_fresh: bool = True,
) -> dict:
    """Build an immutable snapshot from BiQuote's documented OHLC endpoint.

    Only completed, non-backfilled bars are admitted. The endpoint is public and
    keyless; this adapter records attribution and does not imply a redistribution
    licence or validated trading edge.
    """
    import hashlib
    import json
    from datetime import datetime, timezone, timedelta
    from app.data.egress_policy import validate_https_provider_target

    intervals = {
        "M1": ("1m", 300, 60),
        "M5": ("5m", 288, 5 * 60),
        "M15": ("15m", 192, 15 * 60),
        "M30": ("30m", 192, 30 * 60),
        "H1": ("1h", 168, 60 * 60),
        "H4": ("4h", 180, 4 * 60 * 60),
        "D1": ("1d", 500, 24 * 60 * 60),
    }
    symbol = str(symbol).strip().upper()
    timeframe = str(timeframe).strip().upper()
    if symbol not in {"EURUSD", "GBPUSD", "USDJPY", "DXY"}:
        raise ProviderNotConfigured("BiQuote chart candles are allowlisted only for EURUSD, GBPUSD, USDJPY and DXY")
    if timeframe not in intervals:
        raise ProviderNotConfigured("BiQuote signal timeframe must be M5, M15, H1 or D1")
    interval, limit, seconds = intervals[timeframe]
    base = "https://biquote.io"
    validate_https_provider_target(base, ("biquote.io",), label="BiQuote OHLC market data")
    owned = client is None
    http = client or httpx.Client(timeout=15.0, follow_redirects=False)
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        response = http.get(
            f"{base}/api/{symbol}/ohlc",
            params={"interval": interval, "limit": limit},
            headers={"Accept": "application/json", "Cache-Control": "no-cache"},
        )
        if response.status_code == 429:
            raise ProviderNotConfigured("BiQuote OHLC rate limit reached; retry after provider cooldown")
        response.raise_for_status()
        try:
            raw = response.json()
        except ValueError as exc:
            raise ProviderContractError("BiQuote OHLC response is not valid JSON") from exc
        if not isinstance(raw, dict) or str(raw.get("symbol", "")).upper() != symbol:
            raise ProviderContractError("BiQuote OHLC symbol/response contract mismatch")
        if str(raw.get("interval", "")).lower() != interval:
            raise ProviderContractError("BiQuote OHLC interval/response contract mismatch")
        bars = raw.get("bars")
        if not isinstance(bars, list):
            raise ProviderContractError("BiQuote OHLC bars array is missing")
        candles = []
        for bar in bars:
            if not isinstance(bar, dict) or bar.get("isOpen") is True or bar.get("backfilled") is True:
                continue
            stamp = bar.get("openTime")
            if not isinstance(stamp, str) or not stamp.strip():
                continue
            try:
                parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if parsed.tzinfo is None or parsed.utcoffset() is None:
                    continue
                stamp = parsed.astimezone(timezone.utc).isoformat()
                values = {key: float(bar[key]) for key in ("open", "high", "low", "close")}
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            candles.append({"timestamp": stamp, **values})
        candles.sort(key=lambda row: row["timestamp"])
        if len(candles) < 120:
            raise ProviderNotConfigured(
                f"BiQuote supplied only {len(candles)} eligible closed bars for {symbol} {timeframe}; 120 required"
            )
        # The source timestamp is retrieval time; candle freshness is independently
        # checked against the most recent completed bar's close time.
        latest_open = datetime.fromisoformat(candles[-1]["timestamp"].replace("Z", "+00:00"))
        age = (current - (latest_open + timedelta(seconds=seconds))).total_seconds()
        if age < -seconds:
            raise ProviderNotConfigured("BiQuote latest completed candle has an invalid future timestamp")
        if require_fresh and age > max(seconds * 3, 900):
            raise ProviderNotConfigured("BiQuote latest completed candle is stale; fresh data is required for signal generation")
        dataset_id = f"BIQUOTE:{symbol}:{interval}:CLOSED_NON_BACKFILLED"
        identity = json.dumps(
            {"symbol": symbol, "timeframe": timeframe, "dataset_id": dataset_id,
             "source_timestamp": current.isoformat(), "candles": candles}, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        snapshot_id = "biquote-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
        snapshot = {
            "snapshot_id": snapshot_id,
            "symbol": symbol,
            "timeframe": timeframe,
            "source": "BIQUOTE_PUBLIC_MT5_FEED",
            "source_timestamp": current.isoformat(),
            "source_license_ref": "BIQUOTE_PUBLIC_API_DOCUMENTATION_ATTRIBUTION_REQUIRED_TERMS_NOT_INDEPENDENTLY_LICENSE_CERTIFIED",
            "provider_dataset_id": dataset_id,
            "candles": candles,
        }
        try:
            SnapshotRegistry.normalize_and_validate(snapshot)
        except (ValueError, TypeError) as exc:
            raise ProviderContractError(f"BiQuote OHLC snapshot validation failed: {exc}") from exc
        return snapshot
    except httpx.HTTPStatusError as exc:
        raise ProviderContractError(f"BiQuote OHLC returned HTTP {exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise ProviderContractError("BiQuote OHLC request failed; no fallback or synthetic candles used") from exc
    finally:
        if owned:
            http.close()


def fetch_yahoo_snapshot(symbol: str, timeframe: str, *, client: httpx.Client | None = None) -> dict:
    """Adapt Yahoo personal/research chart history into the IMI immutable snapshot contract."""
    from app.data.free_public_adapters import fetch_yahoo_daily_history
    import hashlib
    import json

    payload = fetch_yahoo_daily_history(symbol, timeframe, client=client)
    provider_id = payload["provider_id"]
    license_reference = "YAHOO_FINANCE_PERSONAL_RESEARCH_ONLY_NO_REDISTRIBUTION"
    dataset_id = payload["dataset_id"]
    candles = payload["candles"]
    source_timestamp = candles[-1]["timestamp"]
    identity = json.dumps({"symbol": symbol.upper(), "timeframe": timeframe.upper(),
                            "dataset_id": dataset_id, "source_timestamp": source_timestamp,
                            "candles": candles}, sort_keys=True, separators=(",", ":"), allow_nan=False)
    snapshot_id = "yahoo-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
    standard = {"provider_id": provider_id, "dataset_id": dataset_id,
                "license_reference": license_reference, "snapshot_id": snapshot_id,
                "source_timestamp": source_timestamp, "symbol": symbol.upper(),
                "timeframe": timeframe.upper(), "candles": candles}
    config = ProviderConfig(base_url="https://query1.finance.yahoo.com", token="public-research",
                            provider_id=provider_id, license_reference=license_reference,
                            dataset_id=dataset_id, allowed_hosts=("query1.finance.yahoo.com",))
    return validate_provider_payload(standard, config=config, symbol=symbol, timeframe=timeframe)

