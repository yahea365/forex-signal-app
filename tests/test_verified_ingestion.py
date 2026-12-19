from datetime import datetime, timezone, timedelta
import unittest

from app.data.providers.verified_ingestion import (
    IngestionRejected, ProviderReview, build_snapshot, canonical_checksum,
)


def candles():
    return [
        {"timestamp": "2026-12-19T10:00:00Z", "open": 1.1, "high": 1.2, "low": 1.0, "close": 1.15},
        {"timestamp": "2026-12-19T10:05:00Z", "open": 1.15, "high": 1.25, "low": 1.1, "close": 1.2},
    ]


class VerifiedIngestionTests(unittest.TestCase):
    def setUp(self):
        self.review = ProviderReview("fixture-reviewed", True, True, True, "terms-2026-01")

    def build(self, **overrides):
        args = dict(
            review=self.review, symbol="EURUSD", timeframe="M5",
            candles=candles(), source_timestamp="2026-12-19T10:05:00Z",
            received_timestamp="2026-12-19T10:06:00Z",
        )
        args.update(overrides)
        return build_snapshot(**args)

    def test_snapshot_is_research_only_and_checksum_stable(self):
        snap = self.build()
        self.assertEqual(snap.status, "RESEARCH_ONLY")
        self.assertEqual(snap.checksum_sha256, canonical_checksum(candles()))
        self.assertEqual(len(snap.snapshot_id), 64)

    def test_disabled_or_unreviewed_provider_rejected(self):
        with self.assertRaisesRegex(IngestionRejected, "provider_disabled"):
            self.build(review=ProviderReview("fixture-reviewed"))
        with self.assertRaisesRegex(IngestionRejected, "license_review_pending"):
            self.build(review=ProviderReview("fixture-reviewed", True, True, False))

    def test_source_time_must_equal_last_candle(self):
        with self.assertRaisesRegex(IngestionRejected, "source_timestamp_not_latest_candle"):
            self.build(source_timestamp="2026-12-19T10:00:00Z")

    def test_naive_timestamp_rejected(self):
        with self.assertRaisesRegex(IngestionRejected, "timestamp_timezone_required"):
            self.build(received_timestamp="2026-12-19T10:06:00")

    def test_out_of_order_candles_rejected(self):
        rows = list(reversed(candles()))
        with self.assertRaisesRegex(IngestionRejected, "candle_timestamps_not_strictly_increasing"):
            self.build(candles=rows)

    def test_receipt_time_cannot_be_earlier_than_source(self):
        with self.assertRaisesRegex(IngestionRejected, "receipt_precedes_source_time"):
            self.build(received_timestamp="2026-12-19T10:04:00Z")

    def test_stale_data_rejected(self):
        with self.assertRaisesRegex(IngestionRejected, "snapshot_stale"):
            self.build(received_timestamp="2026-12-19T10:30:00Z")

    def test_invalid_ohlc_rejected(self):
        rows = candles()
        rows[-1]["high"] = 1.0
        with self.assertRaisesRegex(IngestionRejected, "candle_high_invalid"):
            self.build(candles=rows)


if __name__ == "__main__":
    unittest.main()
