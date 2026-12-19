import pytest

from app.research.behavioral_invention import market_behavior_features


def candles(count=60):
    rows=[]
    price=1.1
    for i in range(count):
        close=price+0.0001
        rows.append({"open":price,"high":close+0.0001,
            "low":price-0.0001,"close":close})
        price=close
    return rows


def test_behavior_features_reject_nan_and_infinite_market_values():
    rows=candles()
    rows[10]["close"]=float("nan")
    with pytest.raises(ValueError,match="invalid OHLC"):
        market_behavior_features(rows)
    rows=candles()
    rows[10]["high"]=float("inf")
    with pytest.raises(ValueError,match="invalid OHLC"):
        market_behavior_features(rows)
