"""Canonical primary timeframe contract for the four IMI research families.

Chief governance remains independent of this routing contract. Consumers must
import this mapping instead of defining their own family/timeframe tables.
"""
from types import MappingProxyType

FAMILY_TIMEFRAMES = MappingProxyType({
    "SCALP": "M5",
    "SWING": "H1",
    "MULTI_DAY": "D1",
    "FUTURE_TURNING_POINT": "M15",
})
