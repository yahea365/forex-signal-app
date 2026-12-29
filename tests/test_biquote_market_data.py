import unittest

from elia98_market_data import BiQuoteMarketData, MarketDataError


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeHttpClient:
    def __init__(self, payload):
        self.payload = payload
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return FakeResponse(self.payload)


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
            "EURUSD", payload, now_ms=self.now, max_age_ms=10_000
        )
        self.assertEqual(quote["provider"], "BiQuote")
        self.assertAlmostEqual(quote["spread_pips"], 0.8)

    def test_accepts_usdjpy_three_decimal_price_and_jpy_pip_size(self):
        payload = {
            "bid": 155.345, "ask": 155.350,
            "timestamp": "2027-01-15T08:00:00Z",
            "source": "test-provider", "marketState": "open", "stale": False,
        }
        quote = BiQuoteMarketData.validate_quote(
            "USDJPY", payload, now_ms=self.now, max_age_ms=10_000
        )
        self.assertEqual(quote["pip_size"], 0.01)
        self.assertEqual(quote["price_decimals"], 3)
        self.assertAlmostEqual(quote["spread_pips"], 0.5)

    def test_rejects_usdjpy_quote_with_more_than_three_decimals(self):
        payload = {
            "bid": 155.3456, "ask": 155.3506,
            "timestamp": "2027-01-15T08:00:00Z",
            "source": "test-provider", "marketState": "open", "stale": False,
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("USDJPY", payload, now_ms=self.now)

    def test_accepts_only_closed_three_decimal_usdjpy_candles(self):
        rows = []
        for index in range(60):
            rows.append({
                "openTime": self.now - (60-index) * 300_000,
                "open": 155.300, "high": 155.400, "low": 155.200,
                "close": 155.350, "isOpen": False,
            })
        bars = BiQuoteMarketData.validate_bars(
            "USDJPY", "M5", {"bars": rows}, now_ms=self.now
        )
        self.assertEqual(len(bars), 60)
        self.assertTrue(all(bar["complete"] for bar in bars))
        self.assertEqual(bars[-1]["close"], 155.350)

    def test_rejects_usdjpy_candle_with_invalid_precision(self):
        rows = [{
            "openTime": self.now - (60-index) * 300_000,
            "open": 155.3001, "high": 155.400, "low": 155.200,
            "close": 155.350, "isOpen": False,
        } for index in range(60)]
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_bars("USDJPY", "M5", {"bars": rows}, now_ms=self.now)

    def test_rejects_stale_quote(self):
        payload = {
            "bid": 1.08, "ask": 1.0801,
            "timestamp": "2027-01-15T07:59:00Z",
            "source": "test-provider", "marketState": "open",
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("EURUSD", payload, now_ms=self.now)

    def test_rejects_quote_older_than_ten_seconds(self):
        payload = {
            "bid": 1.08000, "ask": 1.08008,
            "timestamp": "2027-01-15T07:59:49Z",
            "source": "test-provider", "marketState": "open", "stale": False,
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote(
                "EURUSD", payload, now_ms=self.now, max_age_ms=10_000
            )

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

    def test_rejects_spread_above_pair_limit(self):
        payload = {
            "bid": 1.08000, "ask": 1.08010,
            "timestamp": "2027-01-15T08:00:00Z",
            "source": "test-provider", "marketState": "open",
        }
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_quote("EURUSD", payload, now_ms=self.now)

    def test_accepts_only_closed_valid_candles(self):
        rows = []
        for index in range(60):
            rows.append({
                "openTime": self.now - (60 - index) * 300_000,
                "open": 1.0800, "high": 1.0810, "low": 1.0790,
                "close": 1.0805, "isOpen": False,
            })
        rows.extend([
            {"openTime": self.now, "open": 1.08, "high": 1.081,
             "low": 1.079, "close": 1.0805, "isOpen": True},
            {"openTime": self.now - 61 * 300_000, "open": 1.08, "high": 1.079,
             "low": 1.081, "close": 1.0805, "isOpen": False},
        ])
        bars = BiQuoteMarketData.validate_bars(
            "EURUSD", "M5", {"bars": rows}, now_ms=self.now
        )
        self.assertEqual(len(bars), 60)
        self.assertTrue(all(bar["complete"] for bar in bars))

    def test_fetch_candles_uses_biquote_ohlc_and_updates_readiness(self):
        rows = []
        for index in range(60):
            rows.append({
                "openTime": self.now - (60-index) * 300_000,
                "open": 1.0800, "high": 1.0810, "low": 1.0790,
                "close": 1.0805, "isOpen": False,
            })
        client = FakeHttpClient({"bars": rows})
        feed = BiQuoteMarketData(http_client=client)
        candles = feed.fetch_candles("EURUSD", "M5", now_ms=self.now)
        self.assertEqual(len(candles), 60)
        self.assertIn("/api/EURUSD/ohlc", client.urls[0])
        self.assertEqual(feed.status()["candles"]["EURUSD"]["M5"]["count"], 60)

    def test_fetch_quotes_requires_fresh_quotes_for_both_pairs(self):
        payload = {"bid": 1.08, "ask": 1.08008,
                   "timestamp": self.now, "source": "test-provider",
                   "marketState": "open", "stale": False}
        client = FakeHttpClient(payload)
        feed = BiQuoteMarketData(http_client=client, max_quote_age_ms=10_000)
        quotes = feed.fetch_quotes(now_ms=self.now)
        self.assertEqual(set(quotes), {"EURUSD", "GBPUSD", "USDJPY"})
        self.assertEqual(feed.status()["quotes"]["EURUSD"]["state"], "FRESH")
        self.assertEqual(len(client.urls), 3)

    def test_rejects_insufficient_candle_history(self):
        with self.assertRaises(MarketDataError):
            BiQuoteMarketData.validate_bars(
                "GBPUSD", "M15", {"bars": []}, now_ms=self.now
            )


if __name__ == "__main__":
    unittest.main()
