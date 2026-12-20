import pytest
from app.research.segmented_performance import summarize_segmented_oos, session_from_utc


def test_attribution_splits_sessions_and_regimes_without_promoting():
    obs = [
        {"timestamp": "2026-01-05T08:00:00Z", "net_return": 0.001},
        {"timestamp": "2026-01-05T09:00:00Z", "net_return": -0.0002},
        {"timestamp": "2026-01-05T14:00:00Z", "net_return": 0.0005},
    ]
    regimes = {
        "2026-01-05T08:00:00Z": "TRENDING",
        "2026-01-05T09:00:00Z": "TRENDING",
        "2026-01-05T14:00:00Z": "RANGING",
    }
    result = summarize_segmented_oos(
        "SCALP", "tool-x", obs, regimes, True, True, True, True, True)
    assert {(x["session"], x["regime"]) for x in result} == {
        ("LONDON", "TRENDING"), ("OVERLAP", "RANGING")}
    assert all(x["promotion"] == "FORBIDDEN" for x in result)
    assert all(x["net_expectancy_lcb_bps"] is None for x in result)


def test_effective_sample_does_not_exceed_raw_observations():
    obs = [{"timestamp": f"2026-01-05T08:{i:02d}:00Z", "net_return": 0.001}
           for i in range(10)]
    regimes = {x["timestamp"]: "TRENDING" for x in obs}
    result = summarize_segmented_oos(
        "SCALP", "tool-x", obs, regimes, True, True, True, True, True)
    assert result[0]["effective_oos_n"] <= result[0]["raw_oos_observations"]


@pytest.mark.parametrize("bad", [
    [{"timestamp": "2026-01-05T08:00:00", "net_return": 0.1}],
    [{"timestamp": "2026-01-05T08:00:00Z", "net_return": float("nan")}],
    [{"timestamp": "2026-01-05T08:00:00Z", "net_return": 0.1},
     {"timestamp": "2026-01-05T08:00:00Z", "net_return": 0.2}],
])
def test_bad_oos_timestamps_or_returns_fail_closed(bad):
    regimes = {x["timestamp"]: "TRENDING" for x in bad}
    with pytest.raises(ValueError):
        summarize_segmented_oos("SCALP", "tool-x", bad, regimes,
                                True, True, True, True, True)


def test_session_uses_explicit_utc_approximation():
    assert session_from_utc("2026-01-01T08:00:00+00:00") == "LONDON"
    assert session_from_utc("2026-01-01T14:00:00Z") == "OVERLAP"
