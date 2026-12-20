from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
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

    def validate(self, min_bars: int = 30) -> None:
        if self.status != "VALID":
            raise ValueError(f"snapshot status is {self.status}")
        if not all((self.symbol, self.timeframe, self.source, self.source_timestamp, self.snapshot_id)):
            raise ValueError("market snapshot provenance is incomplete")
        try:
            datetime.fromisoformat(self.source_timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("source_timestamp must be ISO-8601") from exc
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
