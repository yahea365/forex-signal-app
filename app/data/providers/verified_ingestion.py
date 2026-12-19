"""Strict, opt-in ingestion primitives for the independent market-intelligence lab.

This module deliberately does not fetch from a named vendor by default. A provider
must be explicitly configured and independently reviewed for authenticity, terms,
and licensing before it can be enabled. All timestamps are source/event times,
never local receipt times.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any, Iterable, Mapping


class IngestionRejected(ValueError):
    """Raised when source data cannot safely become a research snapshot."""


def parse_utc(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise IngestionRejected("timestamp_missing")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IngestionRejected("timestamp_invalid") from exc
    if dt.tzinfo is None:
        raise IngestionRejected("timestamp_timezone_required")
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class ProviderReview:
    provider_id: str
    enabled: bool = False
    source_authenticated: bool = False
    license_reviewed: bool = False
    terms_version: str | None = None

    def assert_usable(self) -> None:
        if not self.enabled:
            raise IngestionRejected("provider_disabled")
        if not self.source_authenticated:
            raise IngestionRejected("source_authentication_pending")
        if not self.license_reviewed or not self.terms_version:
            raise IngestionRejected("license_review_pending")


@dataclass(frozen=True)
class SnapshotEnvelope:
    snapshot_id: str
    provider_id: str
    symbol: str
    timeframe: str
    source_timestamp: str
    received_timestamp: str
    schema_version: str
    checksum_sha256: str
    candles: tuple[Mapping[str, Any], ...]
    status: str = "RESEARCH_ONLY"


def canonical_checksum(candles: Iterable[Mapping[str, Any]]) -> str:
    payload = json.dumps(list(candles), sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    return sha256(payload).hexdigest()


def build_snapshot(*, review: ProviderReview, symbol: str, timeframe: str,
                   candles: Iterable[Mapping[str, Any]], source_timestamp: str,
                   received_timestamp: str, schema_version: str = "ohlcv-v1",
                   max_receipt_lag_seconds: int = 900) -> SnapshotEnvelope:
    review.assert_usable()
    if not symbol or not timeframe or not schema_version:
        raise IngestionRejected("snapshot_identity_missing")
    rows = tuple(dict(row) for row in candles)
    if len(rows) < 2:
        raise IngestionRejected("insufficient_candles")
    required = {"timestamp", "open", "high", "low", "close"}
    parsed = []
    for row in rows:
        if not required.issubset(row):
            raise IngestionRejected("candle_schema_invalid")
        parsed.append(parse_utc(str(row["timestamp"])))
        for key in ("open", "high", "low", "close"):
            try:
                number = float(row[key])
            except (TypeError, ValueError) as exc:
                raise IngestionRejected("ohlc_non_numeric") from exc
            if number <= 0:
                raise IngestionRejected("ohlc_non_positive")
        if float(row["high"]) < max(float(row["open"]), float(row["close"]), float(row["low"])):
            raise IngestionRejected("candle_high_invalid")
        if float(row["low"]) > min(float(row["open"]), float(row["close"]), float(row["high"])):
            raise IngestionRejected("candle_low_invalid")
    if any(b <= a for a, b in zip(parsed, parsed[1:])):
        raise IngestionRejected("candle_timestamps_not_strictly_increasing")
    source = parse_utc(source_timestamp)
    received = parse_utc(received_timestamp)
    if source != parsed[-1]:
        raise IngestionRejected("source_timestamp_not_latest_candle")
    if received < source:
        raise IngestionRejected("receipt_precedes_source_time")
    lag = (received - source).total_seconds()
    if lag > max_receipt_lag_seconds:
        raise IngestionRejected("snapshot_stale")
    checksum = canonical_checksum(rows)
    identity = f"{review.provider_id}|{symbol}|{timeframe}|{source.isoformat()}|{checksum}"
    snapshot_id = sha256(identity.encode("utf-8")).hexdigest()
    return SnapshotEnvelope(snapshot_id, review.provider_id, symbol, timeframe,
                            source.isoformat(), received.isoformat(), schema_version,
                            checksum, rows)
