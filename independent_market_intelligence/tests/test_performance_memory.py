import pytest

from app.research.performance_memory import summarize_performance


def row(family="SCALP", symbol="EURUSD", session="LONDON", accepted=True,
        outcome="WIN", net_return_bps=8.0):
    return {"family": family, "symbol": symbol, "session": session,
            "accepted": accepted, "outcome": outcome, "net_return_bps": net_return_bps}


def test_memory_keeps_family_pair_and_session_groups_separate():
    result = summarize_performance([
        row("SCALP", "EURUSD", "LONDON", True, "WIN", 10),
        row("SWING", "EURUSD", "LONDON", True, "LOSS", -10),
        row("SCALP", "GBPUSD", "LONDON", True, "LOSS", -5),
        row("SCALP", "EURUSD", "ASIA", True, "LOSS", -3),
    ], min_sample=30)
    assert result["group_count"] == 4
    assert {tuple(x["key"].values()) for x in result["groups"]} == {
        ("SCALP", "EURUSD", "LONDON"), ("SWING", "EURUSD", "LONDON"),
        ("SCALP", "GBPUSD", "LONDON"), ("SCALP", "EURUSD", "ASIA"),
    }


def test_small_samples_are_descriptive_and_never_change_thresholds():
    result = summarize_performance([row()], min_sample=30)
    group = result["groups"][0]
    assert group["sample_sufficient_for_review"] is False
    assert group["recommendation"] == "DESCRIPTIVE_ONLY_INSUFFICIENT_SAMPLE"
    assert group["threshold_change"] == 0.0
    assert group["promotion"] == "DISABLED"


def test_rejected_to_tp_and_sl_are_counted_separately():
    result = summarize_performance([
        row(accepted=False, outcome="REJECTED_TP"),
        row(accepted=False, outcome="REJECTED_SL"),
    ], min_sample=30)
    group = result["groups"][0]
    assert group["accepted_closed_trades"] == 0
    assert group["rejected_to_tp"] == 1
    assert group["rejected_to_sl"] == 1


def test_large_negative_sample_only_requests_shadow_review():
    rows = [row(outcome="LOSS", net_return_bps=-5.0) for _ in range(30)]
    result = summarize_performance(rows, min_sample=30)
    group = result["groups"][0]
    assert group["recommendation"] == "SHADOW_REVIEW_NEGATIVE_NET_EXPECTANCY"
    assert group["threshold_change"] == 0.0
    assert group["promotion"] == "DISABLED"


@pytest.mark.parametrize("bad", [
    row(family="UNKNOWN"), row(symbol="AUDUSD"), row(session="TOKYO"),
    row(accepted=False, outcome="WIN"), row(outcome="REJECTED_TP"),
])
def test_invalid_observation_contract_is_rejected(bad):
    with pytest.raises(ValueError):
        summarize_performance([bad])


def test_rejects_too_small_minimum_sample_setting():
    with pytest.raises(ValueError):
        summarize_performance([], min_sample=5)


def test_sqlite_memory_is_append_only_and_deduplicates(tmp_path):
    from app.research.performance_memory import PerformanceMemoryStore

    store = PerformanceMemoryStore(str(tmp_path / "memory.sqlite3"))
    first = row()
    result = store.add_many([first, first])
    assert result == {"received": 2, "inserted": 1, "duplicates_ignored": 1}
    assert store.list() == [first]
