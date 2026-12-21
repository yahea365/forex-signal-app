from app.research.signal_path_evaluator import evaluate_signal_path


BASE = {
    "direction": "BUY",
    "created_at": "2026-12-21T10:00:00Z",
    "entry_low": 1.1000,
    "entry_high": 1.1010,
    "stop_loss": 1.0980,
    "targets": [1.1030, 1.1050],
}


def bar(ts, o, h, l, c):
    return {"timestamp": ts, "open": o, "high": h, "low": l, "close": c}


def test_buy_signal_requires_entry_then_detects_take_profit():
    result = evaluate_signal_path(BASE, [
        bar("2026-12-21T10:05:00Z", 1.1020, 1.1025, 1.1015, 1.1020),
        bar("2026-12-21T10:10:00Z", 1.1020, 1.1032, 1.1018, 1.1030),
    ], as_of="2026-12-21T10:11:00Z")
    assert result["status"] == "HIT_TP"
    assert result["first_target_touched"] == 1.1030


def test_buy_signal_detects_stop_loss_after_entry():
    result = evaluate_signal_path(BASE, [
        bar("2026-12-21T10:05:00Z", 1.1005, 1.1010, 1.1000, 1.1007),
        bar("2026-12-21T10:10:00Z", 1.1000, 1.1002, 1.0979, 1.0981),
    ], as_of="2026-12-21T10:11:00Z")
    assert result["status"] == "HIT_SL"


def test_same_bar_stop_and_target_is_not_guessed():
    result = evaluate_signal_path(BASE, [
        bar("2026-12-21T10:05:00Z", 1.1005, 1.1032, 1.0979, 1.1000),
    ], as_of="2026-12-21T10:06:00Z")
    assert result["status"] == "AMBIGUOUS_ENTRY_AND_EXIT_SAME_BAR"


def test_no_entry_means_no_sl_tp_result():
    result = evaluate_signal_path(BASE, [
        bar("2026-12-21T10:05:00Z", 1.1020, 1.1025, 1.1015, 1.1020),
    ], as_of="2026-12-21T10:06:00Z")
    assert result["status"] == "NOT_ENTERED"


def test_sell_signal_detects_take_profit():
    sell = {
        **BASE, "direction": "SELL", "entry_low": 1.2000, "entry_high": 1.2010,
        "stop_loss": 1.2030, "targets": [1.1980, 1.1950],
    }
    result = evaluate_signal_path(sell, [
        bar("2026-12-21T10:05:00Z", 1.2005, 1.2010, 1.2000, 1.2003),
        bar("2026-12-21T10:10:00Z", 1.2000, 1.2002, 1.1978, 1.1981),
    ], as_of="2026-12-21T10:11:00Z")
    assert result["status"] == "HIT_TP"
    assert result["first_target_touched"] == 1.1980


def test_rejects_non_chronological_or_ambiguous_time_bars():
    bars = [
        bar("2026-12-21T10:06:00Z", 1.1, 1.101, 1.099, 1.1),
        bar("2026-12-21T10:05:00Z", 1.1, 1.101, 1.099, 1.1),
    ]
    import pytest
    with pytest.raises(ValueError):
        evaluate_signal_path(BASE, bars, as_of="2026-12-21T10:07:00Z")
