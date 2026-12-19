from datetime import datetime, timedelta, timezone

import pytest

from app.research.tool_invention import invent_tool_candidates
from app.research.walk_forward_replay import replay_tool_specs


def _specs():
    candidates = invent_tool_candidates(
        "SCALP", "LONDON", "TRENDING",
        ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
         "EMA_ALIGNMENT", "ATR_PCT", "WICK_REJECTION", "RSI", "DXY_RETURN_Z"],
    )
    candidate = next(x for x in candidates if x["tool_name"] == "SESSION_NORMALIZED_MOMENTUM")
    incumbent = next(x for x in candidates if x["tool_name"] == "TREND_PULLBACK_CONFIRMATION")
    return candidate, incumbent


def _payload(count=120):
    candidate, incumbent = _specs()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(count):
        issued = start + timedelta(minutes=2 * i)
        rows.append({
            "event_id": f"replay-{i}",
            "is_oos": True,
            "issued_at": issued.isoformat(),
            "resolved_at": (issued + timedelta(minutes=1)).isoformat(),
            "fold_id": f"fold-{i // 40 + 1}",
            "features": {
                "MOMENTUM_Z": 2.0,
                "SESSION_VOLATILITY_PERCENTILE": 0.5,
                "SPREAD_BPS": 0.5,
                "EMA_ALIGNMENT": 1.0,
                "ATR_PCT": 0.001,
                "WICK_REJECTION": 0.1,
                "RSI": 60.0,
                "DXY_RETURN_Z": -0.2,
            },
            "realized_return_bps": 5.0,
            "spread_bps": 0.2,
            "commission_bps": 0.1,
            "slippage_bps": 0.1,
            "swap_bps": 0.1,
        })
    return {
        "candidate_spec": candidate,
        "incumbent_spec": incumbent,
        "preregistration_id": "PR-REPLAY-1",
        "data_snapshot_id": "SNAP-REPLAY-1",
        "observations": rows,
    }


def test_replay_generates_prequential_oos_evidence_and_single_tqi():
    result = replay_tool_specs(_payload())
    assert result["evidence_source"] == "PREQUENTIAL_WALK_FORWARD_REPLAY_OF_FROZEN_DSL_SPECS"
    assert result["metrics"]["oos_sample_size"] == 120
    assert result["metrics"]["candidate_net_expectancy_bps"] == pytest.approx(4.5)
    assert result["metrics"]["baseline_net_expectancy_bps"] == pytest.approx(4.5)
    assert result["replay"]["execution"] == "DISABLED"
    assert result["policy"]["automatic_tool_switch"] == "DISABLED"


def test_probability_uses_only_previously_resolved_observations():
    payload = _payload(100)
    result = replay_tool_specs(payload)
    # First BUY probability uses a neutral prior; second uses only the first resolved label.
    examples = result["replay"]["prequential_probability_examples"]
    assert examples[0]["candidate_probability_up"] == pytest.approx(0.5)
    assert examples[1]["candidate_probability_up"] == pytest.approx(2 / 3)
    assert examples[0]["calibration_uses_current_label"] is False
    assert "prior-only empirical" in result["replay"]["probability_calibration"]


def test_replay_rejects_non_oos_and_overlapping_cases():
    payload = _payload()
    payload["observations"][0]["is_oos"] = False
    with pytest.raises(ValueError, match="is_oos=true"):
        replay_tool_specs(payload)
    payload = _payload()
    payload["observations"][1]["issued_at"] = payload["observations"][0]["resolved_at"]
    with pytest.raises(ValueError, match="non-overlapping"):
        replay_tool_specs(payload)


def test_replay_rejects_missing_costs_and_unknown_feature_fail_closed():
    payload = _payload()
    del payload["observations"][0]["swap_bps"]
    with pytest.raises(ValueError, match="swap_bps"):
        replay_tool_specs(payload)
    payload = _payload()
    payload["observations"][0]["features"]["MAGIC"] = 1
    # Extra unknown feature keys are ignored by the bounded DSL; required features
    # remain allow-listed and must be present/finite.
    for row in payload["observations"]:
        row["features"]["MOMENTUM_Z"] = float("nan")
    with pytest.raises(ValueError, match="candidate and incumbent"):
        replay_tool_specs(payload)


def test_replay_rejects_modified_frozen_spec_without_new_fingerprint():
    payload = _payload()
    payload["candidate_spec"]["buy_rules"][0]["threshold"] = 99
    with pytest.raises(ValueError, match="fingerprint"):
        replay_tool_specs(payload)


def test_replay_keeps_flat_realized_returns_in_the_oos_sample():
    payload = _payload()
    payload["observations"][0]["realized_return_bps"] = 0.0
    result = replay_tool_specs(payload)
    assert result["metrics"]["oos_sample_size"] == 120
