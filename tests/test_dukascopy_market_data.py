import unittest

from elia98_market_data import DukascopyJForexBridge, MarketDataError


class DukascopySnapshotContractTests(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000_000
        self.payload = {
            "provider": "dukascopy-jforex",
            "snapshot_id": "snap-test-001",
            "received_at_ms": self.now,
            "quotes": {
                "EURUSD": {"bid": 1.08000, "ask": 1.08010, "timestamp_ms": self.now},
                "GBPUSD": {"bid": 1.27000, "ask": 1.27012, "timestamp_ms": self.now},
            },
        }

    def test_accepts_fresh_bid_ask_for_both_pairs(self):
        result = DukascopyJForexBridge.validate_snapshot(self.payload, now_ms=self.now)
        self.assertTrue(result["data_valid"])
        self.assertAlmostEqual(result["quotes"]["EURUSD"]["spread"], 0.0001)
        self.assertAlmostEqual(result["quotes"]["GBPUSD"]["spread"], 0.00012)

    def test_rejects_missing_pair(self):
        self.payload["quotes"].pop("GBPUSD")
        with self.assertRaises(MarketDataError):
            DukascopyJForexBridge.validate_snapshot(self.payload, now_ms=self.now)

    def test_rejects_stale_quote(self):
        self.payload["quotes"]["EURUSD"]["timestamp_ms"] -= 10_001
        with self.assertRaises(MarketDataError):
            DukascopyJForexBridge.validate_snapshot(self.payload, now_ms=self.now)

    def test_rejects_invalid_spread(self):
        self.payload["quotes"]["EURUSD"]["ask"] = 1.079
        with self.assertRaises(MarketDataError):
            DukascopyJForexBridge.validate_snapshot(self.payload, now_ms=self.now)

    def test_requires_official_provider_identity(self):
        self.payload["provider"] = "mock-feed"
        with self.assertRaises(MarketDataError):
            DukascopyJForexBridge.validate_snapshot(self.payload, now_ms=self.now)


if __name__ == "__main__":
    unittest.main()
