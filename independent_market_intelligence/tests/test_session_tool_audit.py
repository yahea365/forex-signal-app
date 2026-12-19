import pytest

from app.research.session_tool_audit import audit_session_tools


def row(tool_id, outcome="WIN", net=4.0):
    return {
        "family":"SCALP","symbol":"EURUSD","session":"LONDON",
        "market_regime_at_issue":"TRENDING","timeframe":"M5",
        "tool_id":tool_id,"outcome":outcome,"accepted":True,
        "net_return_bps":net,"closed_at":"2026-12-19T10:00:00+00:00",
    }


def test_tool_audit_isolated_by_context_and_never_switches_automatically():
    observations=[row("MOMENTUM") for _ in range(120)]
    observations += [row("BREAKOUT", "LOSS", -2.0) for _ in range(120)]
    other=row("MEAN_REVERSION")
    other["session"]="ASIA"
    observations.append(other)
    result=audit_session_tools(observations,min_sample=100)
    assert result["group_count"]==2
    london=next(group for group in result["groups"] if group["context"]["session"]=="LONDON")
    assert london["top_shadow_review_candidate"] is None or london["top_shadow_review_candidate"]=="MOMENTUM"
    assert result["switch_authorized"] is False
    assert all(tool["automatic_selection"] is False for group in result["groups"] for tool in group["tools"])


def test_tool_audit_requires_minimum_sample_and_positive_net_expectancy():
    observations=[row("SMALL_SAMPLE") for _ in range(29)]
    result=audit_session_tools(observations,min_sample=30)
    tool=result["groups"][0]["tools"][0]
    assert tool["sample_sufficient"] is False
    assert tool["shadow_review_eligible"] is False
    assert result["groups"][0]["top_shadow_review_candidate"] is None


def test_tool_audit_excludes_incomplete_closed_trade_records():
    bad=row("MOMENTUM")
    del bad["closed_at"]
    result=audit_session_tools([bad])
    assert result["group_count"]==0
    assert result["ignored_incomplete_tool_records"]==1


def test_tool_audit_uses_multiple_comparison_adjustment():
    observations=[row(f"TOOL_{i}") for i in range(5) for _ in range(100)]
    result=audit_session_tools(observations,min_sample=100)
    assert "BONFERRONI_ADJUSTED" in result["uncertainty"]
    assert result["groups"][0]["comparison_count"]==5


def test_tool_audit_rejects_naive_close_timestamp():
    bad=row("MOMENTUM")
    bad["closed_at"]="2026-12-19T10:00:00"
    with pytest.raises(ValueError,match="timezone-aware"):
        audit_session_tools([bad])
