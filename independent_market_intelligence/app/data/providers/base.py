from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from app.data.contracts import MarketSnapshot


class MarketDataProvider(ABC):
    @abstractmethod
    def latest(self, symbol: str, timeframe: str) -> MarketSnapshot | None:
        """Return a provenance-complete snapshot or None. Never synthesize prices."""


class EconomicCalendarProvider(ABC):
    @abstractmethod
    def economic_calendar(self, start: datetime, end: datetime) -> list[dict]:
        """Return source-attributed scheduled/released calendar records."""


class NewsProvider(ABC):
    @abstractmethod
    def news(self, category: str = "forex") -> list[dict]:
        """Return source-attributed published news records."""


class MacroRatesProvider(ABC):
    @abstractmethod
    def policy_rates(self, currencies: list[str], start: datetime, end: datetime) -> list[dict]:
        """Return dated policy-rate/yield records with units and source revisions."""


class MicrostructureProvider(ABC):
    @abstractmethod
    def quote(self, symbol: str) -> dict | None:
        """Return bid/ask/spread/venue/time metadata; never infer order flow from OHLC."""
