import lzma
import struct
import unittest

from elia98_market_data import EliaQuantSharedFeed, MarketDataError, _timestamp, _valid_ohlc


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.content = b""

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError("status", request=None, response=None)

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return FakeResponse(self.payload)


class SharedFeedContractTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000_000

    def test_accepts_fresh_attributed_biquote_quote(self):
        client = FakeClient({"timestamp": self.now, "bid": 1.08000, "ask": 1.08010,
                             "source": "test-provider", "marketState": "open", "stale": False})
        feed = EliaQuantSharedFeed(client=client)
        quote = feed._quote("EURUSD", self.now)
        self.assertAlmostEqual(quote["spread_pips"], 1.0)
        self.assertEqual(quote["provider"], "BiQuote")

    def test_rejects_stale_quote(self):
        client = FakeClient({"timestamp": self.now - 10_001, "bid": 1.08, "ask": 1.0801,
                             "source": "test-provider", "marketState": "open", "stale": False})
        feed = EliaQuantSharedFeed(client=client)
        with self.assertRaises(MarketDataError):
            feed._quote("EURUSD", self.now)

    def test_rejects_closed_or_unattributed_quote(self):
        client = FakeClient({"timestamp": self.now, "bid": 1.08, "ask": 1.0801,
                             "source": "", "marketState": "closed", "stale": False})
        feed = EliaQuantSharedFeed(client=client)
        with self.assertRaises(MarketDataError):
            feed._quote("EURUSD", self.now)

    def test_timestamp_accepts_seconds_milliseconds_and_iso(self):
        self.assertEqual(_timestamp(self.now // 1000), self.now)
        self.assertEqual(_timestamp(self.now), self.now)
        self.assertEqual(_timestamp("2027-01-15T08:00:00Z"), 1_800_000_000_000)

    def test_rejects_incomplete_or_invalid_ohlc(self):
        row = {"ts": self.now - 3_600_000, "open": 1.1, "high": 1.2,
               "low": 1.0, "close": 1.15}
        self.assertIsNotNone(_valid_ohlc(row, duration_ms=3_600_000, now_ms=self.now))
        bad = dict(row, low=1.16)
        self.assertIsNone(_valid_ohlc(bad, duration_ms=3_600_000, now_ms=self.now))
        open_bar = dict(row, ts=self.now - 1_000)
        self.assertIsNone(_valid_ohlc(open_bar, duration_ms=3_600_000, now_ms=self.now))

    def test_decodes_real_tick_midpoint_records(self):
        record = struct.pack(">IIIff", 1_000, 108_010, 108_000, 1.0, 1.0)
        ticks = EliaQuantSharedFeed._decode_ticks(lzma.compress(record), self.now)
        self.assertEqual(len(ticks), 1)
        self.assertEqual(ticks[0][0], self.now + 1_000)
        self.assertAlmostEqual(ticks[0][1], 1.08005)

    def test_feed_has_no_jforex_account_or_bridge_requirement(self):
        feed = EliaQuantSharedFeed(client=FakeClient({}))
        self.assertTrue(callable(feed.fetch_snapshot))
        self.assertFalse(hasattr(feed, "token"))
        self.assertFalse(hasattr(feed, "base_url"))


if __name__ == "__main__":
    unittest.main()
