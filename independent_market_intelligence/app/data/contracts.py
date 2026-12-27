from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

DataStatus = Literal["VALID", "NO_DATA", "STALE", "INVALID"]

@dataclass(frozen=True)
class MarketSnapshot:
    symbol: str
    timeframe: str
    candles: tuple[dict, ...]
    source: str
    source_timestamp: str
    snapshot_id: str
    status: DataStatus = "VALID"

    def validate(
        self, min_bars: int = 30, *, now: datetime | None = None,
        max_future_skew_seconds: int = 120,
    ) -> None:
        if self.status != "VALID":
            raise ValueError(f"snapshot status is {self.status}")
        if not all((self.symbol, self.timeframe, self.source, self.source_timestamp, self.snapshot_id)):
            raise ValueError("market snapshot provenance is incomplete")
        try:
            source_time = datetime.fromisoformat(self.source_timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("source_timestamp must be ISO-8601") from exc
        if source_time.tzinfo is None or source_time.utcoffset() is None:
            raise ValueError("source_timestamp must include a timezone")
        if isinstance(max_future_skew_seconds, bool) or not 0 <= max_future_skew_seconds <= 300:
            raise ValueError("max_future_skew_seconds must be between 0 and 300")
        reference_now = now or datetime.now(timezone.utc)
        if reference_now.tzinfo is None or reference_now.utcoffset() is None:
            raise ValueError("now must include a timezone")
        if source_time.astimezone(timezone.utc) > reference_now.astimezone(timezone.utc) + timedelta(seconds=max_future_skew_seconds):
            raise ValueError("source_timestamp is too far in the future")
        if len(self.candles) < min_bars:
            raise ValueError(f"at least {min_bars} candles are required")
        previous = None
        for candle in self.candles:
            values = [candle.get(k) for k in ("open", "high", "low", "close")]
            if any(not isinstance(v, (int, float)) for v in values):
                raise ValueError("OHLC values must be numeric")
            o, h, l, c = values
            if min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h):
                raise ValueError("invalid OHLC candle")
            ts = candle.get("timestamp")
            if not ts or (previous is not None and ts <= previous):
                raise ValueError("candles must have increasing timestamps")
            previous = ts
