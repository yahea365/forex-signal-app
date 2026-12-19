from abc import ABC, abstractmethod
from app.data.contracts import MarketSnapshot

class MarketDataProvider(ABC):
    @abstractmethod
    def latest(self, symbol: str, timeframe: str) -> MarketSnapshot | None:
        """Return a provenance-complete snapshot or None. Never synthesize prices."""
