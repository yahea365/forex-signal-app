"""Authenticated, read-only API surface for configured vendor context feeds."""
from __future__ import annotations

import hmac
import os
from datetime import date
from fastapi import APIRouter, Header, HTTPException, Query

from app.data.vendor_adapters import (
    VendorNotConfigured, VendorContractError, fetch_twelvedata_fx_candles,
    fetch_finnhub_forex_news, fetch_finnhub_economic_calendar, fetch_fred_observations,
)

router = APIRouter(prefix="/api/data/vendors", tags=["vendor data"])


def _authorize(token: str | None) -> None:
    expected = os.getenv("IMI_API_TOKEN", "").strip()
    if not expected or len(expected) < 32 or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing IMI API token")


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except VendorNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (VendorContractError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/fx-candles")
def fx_candles(symbol: str = Query("EUR/USD", max_length=7),
               interval: str = Query("5min", max_length=5),
               outputsize: int = Query(500, ge=1, le=5000),
               authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_twelvedata_fx_candles, symbol, interval, outputsize)


@router.get("/forex-news")
def forex_news(start: date | None = None, end: date | None = None,
               authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_finnhub_forex_news, start=start, end=end)


@router.get("/economic-calendar")
def economic_calendar(start: date | None = None, end: date | None = None,
                      authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_finnhub_economic_calendar, start=start, end=end)


@router.get("/fred")
def fred(series_id: str = Query(..., min_length=1, max_length=80),
         start: date | None = None, end: date | None = None,
         authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return _run(fetch_fred_observations, series_id, start=start, end=end)
