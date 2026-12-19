from app.data.providers.base import MarketDataProvider

class DisabledMarketDataProvider(MarketDataProvider):
    def latest(self, symbol: str, timeframe: str):
        return None
