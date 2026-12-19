from datetime import datetime, timedelta, timezone

import pytest

from app.research.snapshot_research_cycle import run_snapshot_research_cycle


def snapshot(snapshot_id="SNAP-PAIR-1", symbol="EURUSD", timeframe="M5", spread=False):
    start = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
    candles = []
    for i in range(130):
        close = 1.10 + i * 0.0001
        row = {
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": close - 0.00005, "high": close + 0.0001,
            "low": close - 0.0001, "close": close,
        }
        if spread:
            row["spread_bps"] = 1.2
        candles.append(row)
    return {
        "snapshot_id": snapshot_id, "symbol": symbol, "timeframe": timeframe,
        "source": "UNIT_TEST_FIXTURE", "source_timestamp": candles[-1]["timestamp"],
        "checksum_sha256": "a" * 64, "candles": candles,
    }


def test_snapshot_cycle_derives_features_from_verified_snapshot_not_caller_list():
    result = run_snapshot_research_cycle(
        snapshot(), [], timestamp_semantics="BAR_CLOSE",
        min_sample=100,
    )
    evidence = result["market_feature_evidence"]
    assert evidence["snapshot_integrity"] == "CHECKSUM_VERIFIED_BY_SNAPSHOT_REGISTRY"
    assert "ATR_PCT" in evidence["available_features"]
    assert "SPREAD_BPS" not in evidence["available_features"]
    assert "DXY_RETURN_Z" not in evidence["available_features"]
    assert result["caller_supplied_feature_list_used"] is False
    assert result["trade_execution"] == "DISABLED"


def test_snapshot_cycle_requires_explicit_timestamp_semantics():
    with pytest.raises(ValueError):
        run_snapshot_research_cycle(snapshot(), [], timestamp_semantics="GUESS")


def test_snapshot_cycle_requires_matching_dxy_timeframe():
    with pytest.raises(ValueError):
        run_snapshot_research_cycle(
            snapshot(), [], timestamp_semantics="BAR_CLOSE",
            dxy_snapshot=snapshot("SNAP-DXY", "DXY", "H1"),
        )


def test_snapshot_cycle_requires_spread_provenance():
    with pytest.raises(ValueError):
        run_snapshot_research_cycle(
            snapshot(), [], timestamp_semantics="BAR_CLOSE",
            spread_by_timestamp={},
        )


def test_snapshot_cycle_does_not_invent_external_features():
    result = run_snapshot_research_cycle(
        snapshot(), [], timestamp_semantics="BAR_CLOSE",
    )
    features = result["market_feature_evidence"]["latest_features"]
    assert features["SPREAD_BPS"] is None
    assert features["DXY_RETURN_Z"] is None
