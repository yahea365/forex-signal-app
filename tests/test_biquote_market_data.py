import unittest

from elia98_market_data import BiQuoteMarketData, MarketDataError


class BiQuoteValidationTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000_000

    def test_accepts_fresh_attributed_bid_ask(self):
        payload = {
            "bid": 1.08000, "ask": 1.08008,
            "timestamp": "2027-01-15T08:00:00Z",
            "source": "test-provider", "marketState": "open", "stale": False,
        }
        quote = BiQuoteMarketData.validate_quote(
            "EURUSD", payload, now_ms=self.now, max_age_ms=30_000
        )
        self.assertEqual(quote["provider"], "BiQuote")
        self.assertAlmostEqual(quote["spread_pips"], 0.8)

    def test_rejects_stale_quote(self):
        payload = {
            "bid": 1.08, "ask": 1.0801,
            "timestamp": "2027-01-15T07:59:00Z",
            "source": "test-provider", "marketState": "open",
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("EURUSD", payload, now_ms=self.now)

    def test_rejects_closed_market(self):
        payload = {
            "bid": 1.08, "ask": 1.0801,
            "timestamp": "2027-01-15T08:00:00Z",
            "source": "test-provider", "marketState": "closed",
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("EURUSD", payload, now_ms=self.now)

    def test_rejects_missing_source(self):
        payload = {
            "bid": 1.08, "ask": 1.0801,
            "timestamp": "2027-01-15T08:00:00Z", "marketState": "open",
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("EURUSD", payload, now_ms=self.now)

    def test_rejects_inverted_bid_ask(self):
        payload = {
            "bid": 1.081, "ask": 1.0801,
            "timestamp": "2027-01-15T08:00:00Z",
            "source": "test-provider", "marketState": "open",
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("EURUSD", payload, now_ms=self.now)

    def test_accepts_only_closed_valid_candles(self):
        payload = {"bars": [
            {"openTime": "2027-01-15T07:55:00Z", "open": 1.08, "high": 1.081,
             "low": 1.079, "close": 1.0805, "isOpen": False},
            {"openTime": "2027-01-15T08:00:00Z", "open": 1.08, "high": 1.081,
             "low": 1.079, "close": 1.0805, "isOpen": True},
            {"openTime": "2027-01-15T07:50:00Z", "open": 1.08, "high": 1.079,
             "low": 1.081, "close": 1.0805, "isOpen": False},
        ]}
        bars = BiQuoteMarketData.validate_bars("EURUSD", "M5", payload, now_ms=self.now)
        self.assertEqual(len(bars), 1)
        self.assertTrue(bars[0]["complete"])

    def test_rejects_insufficient_candle_history(self):
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_bars(
                "GBPUSD", "M15", {"bars": []}, now_ms=self.now
            )


if __name__ == "__main__":
    unittest.main()
