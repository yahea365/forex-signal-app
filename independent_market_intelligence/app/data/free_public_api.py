"""Authenticated endpoints for keyless/free public research data sources."""
from datetime import date
import hmac
import os
from fastapi import APIRouter, Header, HTTPException, Query
import httpx

from app.data.biquote_live import fetch_biquote_live_quotes, BiQuoteUnavailable, BiQuoteContractError
from app.data.provider_client import fetch_biquote_snapshot, ProviderNotConfigured, ProviderContractError
from app.data.biquote_context import (
    BiQuoteContextUnavailable, BiQuoteContextContractError,
    fetch_biquote_economic_calendar, fetch_biquote_market_news,
)
from app.data.free_public_adapters import (
    FreeSourceUnavailable, FreeSourceContractError,
    fetch_gdelt_news, fetch_frankfurter_rates, fetch_ecb_reference_rates,
    fetch_stooq_daily_fx, fetch_stooq_daily_index, fetch_yahoo_daily_history, fetch_eurostat_dataset,
)

router = APIRouter(prefix="/api/data/free", tags=["free public data"])


def _authorize(token: str | None):
    expected = os.getenv("IMI_API_TOKEN", "").strip()
    supplied = (token or "").strip()
    if supplied[:7].casefold() == "bearer ":
        supplied = supplied[7:].strip()
    if not expected or len(expected) < 32 or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing IMI API token")


def _run(fn, *args, **kwargs):
    try:
        with httpx.Client(timeout=30.0, follow_redirects=False) as client:
            kwargs["client"] = client
            return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FreeSourceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except FreeSourceContractError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/biquote-live")
def biquote_live(authorization: str | None = Header(default=None)):
    """Read-only indicative live quotes from BiQuote; never authorizes signals or orders."""
    _authorize(authorization)
    try:
        with httpx.Client(timeout=12.0, follow_redirects=False) as client:
            return fetch_biquote_live_quotes(client=client)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="BiQuote response contract failed") from exc
    except BiQuoteUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/biquote-ohlc")
def biquote_ohlc(symbol: str = Query("EURUSD", min_length=3, max_length=6),
                 timeframe: str = Query("H1", max_length=3),
                 authorization: str | None = Header(default=None)):
    """Read-only validated completed OHLC bars from the public BiQuote feed."""
    _authorize(authorization)
    try:
        with httpx.Client(timeout=15.0, follow_redirects=False) as client:
            snapshot = fetch_biquote_snapshot(symbol, timeframe, client=client, require_fresh=False)
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderContractError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "provider_id": snapshot["source"],
        "dataset_id": snapshot["provider_dataset_id"],
        "symbol": snapshot["symbol"],
        "timeframe": snapshot["timeframe"],
        "source_timestamp": snapshot["source_timestamp"],
        "snapshot_id": snapshot["snapshot_id"],
        "count": len(snapshot["candles"]),
        "candles": snapshot["candles"],
        "data_type": "CLOSED_NON_BACKFILLED_BIQUOTE_OHLC",
    }


@router.get("/news")
def news(query: str = Query("forex OR currency OR central bank OR inflation", max_length=600),
         maxrecords: int = Query(50, ge=1, le=250), timespan: str = Query("24h", max_length=3),
         authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_gdelt_news, query, maxrecords, timespan)


@router.get("/fx-reference")
def fx_reference(base: str = Query("EUR", min_length=3, max_length=3),
                 symbols: str = Query("USD,GBP,JPY", max_length=100),
                 start: date | None = None, end: date | None = None,
                 authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_frankfurter_rates, base, symbols, start, end)


@router.get("/ecb-reference")
def ecb_reference(base: str = Query("USD", min_length=3, max_length=3),
                  start: date | None = None, end: date | None = None,
                  authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_ecb_reference_rates, base, start, end)


@router.get("/fx-history")
def fx_history(symbol: str = Query("EURUSD", min_length=6, max_length=6),
               start: date | None = None, end: date | None = None,
               authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_stooq_daily_fx, symbol, start, end)



@router.get("/index-history")
def index_history(symbol: str = Query("DXY", min_length=2, max_length=4),
                  start: date | None = None, end: date | None = None,
                  authorization: str | None = Header(default=None)):
    """Real daily DXY/index history; returns no proxy if the source is unavailable."""
    _authorize(authorization)
    return _run(fetch_stooq_daily_index, symbol, start, end)


@router.get("/yahoo-history")
def yahoo_history(symbol: str = Query("EURUSD", min_length=3, max_length=6),
                  timeframe: str = Query("D1", max_length=3),
                  authorization: str | None = Header(default=None)):
    """Yahoo public FX/index chart data for supported intervals, research-only, with provenance."""
    _authorize(authorization)
    return _run(fetch_yahoo_daily_history, symbol, timeframe)

@router.get("/eurostat")
def eurostat(dataset_id: str = Query(..., min_length=1, max_length=100),
             lang: str = Query("en", min_length=2, max_length=2),
             filters: str = Query("", max_length=1200),
             authorization: str | None = Header(default=None)):
    _authorize(authorization)
    parsed = {}
    if filters:
        for part in filters.split(","):
            if "=" not in part:
                raise HTTPException(status_code=422, detail="filters format: dimension=value,dimension=value")
            key, value = part.split("=", 1)
            parsed[key.strip()] = value.strip()
    return _run(fetch_eurostat_dataset, dataset_id, filters=parsed, lang=lang)


@router.get("/context/latest")
def latest_context(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    path = root / "data" / "market_scans" / "latest_scan_with_context.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="No scheduled free public context bundle has been stored yet")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Stored public context report is unreadable") from exc
    return payload



@router.get("/biquote-calendar")
def biquote_calendar(
    limit: int = Query(100, ge=1, le=500),
    countries: str = Query("US,DE,FR,IT,ES,NL,GB,JP,CA,AU,CH", max_length=200),
    importance: str = Query("medium", pattern="^(low|medium|high)$"),
    authorization: str | None = Header(default=None),
):
    """Upcoming real macro events; null actual/forecast values mean not published."""
    _authorize(authorization)
    try:
        with httpx.Client(timeout=15.0, follow_redirects=False) as client:
            return fetch_biquote_economic_calendar(
                limit=limit, countries=countries, importance=importance, client=client,
            )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="BiQuote calendar response contract failed") from exc
    except BiQuoteContextUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except BiQuoteContextContractError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/biquote-news")
def biquote_news(
    symbol: str | None = Query(default=None, max_length=16),
    language: str = Query("en", min_length=2, max_length=3),
    country: str = Query("US", min_length=2, max_length=2),
    max_results: int = Query(30, ge=1, le=50),
    authorization: str | None = Header(default=None),
):
    """Source-labelled BiQuote financial news; source timestamps are preserved."""
    _authorize(authorization)
    try:
        with httpx.Client(timeout=15.0, follow_redirects=False) as client:
            return fetch_biquote_market_news(
                symbol=symbol, language=language, country=country,
                max_results=max_results, client=client,
            )
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="BiQuote news response contract failed") from exc
    except BiQuoteContextUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except BiQuoteContextContractError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
