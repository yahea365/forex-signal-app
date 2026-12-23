from pathlib import Path


EA_PATH = Path(__file__).parents[1] / "mt4" / "Experts" / "IMI_Alpari_Demo_Only_EA.mq4"


def test_demo_ea_is_disarmed_and_demo_identity_is_mandatory():
    source = EA_PATH.read_text(encoding="utf-8")
    assert "input bool   EnableDemoOrders = false;" in source
    assert "if(!IsDemo())" in source
    assert 'StringFind(UpperAscii(AccountCompany()), "ALPARI", 0) < 0' in source
    assert "AccountServer() != AllowedDemoServer" in source
    assert "SignalExpiresAt = 0" in source
    assert "SignalGeneratedAt = 0" in source
    assert "now - SignalGeneratedAt > MaxSignalAgeSeconds" in source
    assert 'AllowedDemoServer = "Alpari-Demo"' in source


def test_demo_ea_has_only_one_single_shot_order_send_and_idempotency_lock():
    source = EA_PATH.read_text(encoding="utf-8")
    assert source.count("OrderSend(") == 1
    assert "GlobalVariableCheck(lockName)" in source
    assert "GlobalVariableSet(lockName" in source
    assert "GlobalVariableDel(claimName)" in source
    assert "no automatic retry" in source.lower()
    assert "g_attempted = true;" in source


def test_demo_ea_checks_contract_cost_and_order_geometry_before_send():
    source = EA_PATH.read_text(encoding="utf-8")
    for marker in (
        "MODE_MINLOT", "MODE_MAXLOT", "MODE_LOTSTEP", "MODE_TICKVALUE",
        "MODE_TICKSIZE", "MODE_SPREAD", "MODE_STOPLEVEL",
        "AccountFreeMarginCheck", "StopLossPrice", "TakeProfitPrice",
        "currentSpread", "currentStopLevel",
    ):
        assert marker in source
    assert "SymbolIsAllowlisted(Symbol())" in source


def test_demo_ea_contains_no_live_mode_or_external_network_transport():
    source = EA_PATH.read_text(encoding="utf-8").lower()
    assert "livemode" not in source
    assert "orderclose(" not in source
    assert "webrequest(" not in source
    assert "socket" not in source



def test_demo_ea_requires_explicit_cost_reserves_and_caps_equity_risk():
    source = EA_PATH.read_text(encoding="utf-8")
    assert "MaxRiskPercentOfEquity = 0.50" in source
    assert "EstimatedRoundTurnCommissionPerLotAccountCurrency = -1.0" in source
    assert "EstimatedSwapReservePerLotAccountCurrency = -1.0" in source
    assert "EstimatedGapRiskReservePerLotAccountCurrency = -1.0" in source
    assert "totalEstimatedRisk > riskLimitMoney" in source
    assert "finalRiskMoney > AccountEquity() * MaxRiskPercentOfEquity / 100.0" in source
    assert "gapReserveMoney" in source
    assert "BLOCKED: estimated stop, slippage, commission, swap and gap reserves exceed risk cap." in source


def test_demo_ea_rechecks_signal_freshness_and_contract_immediately_before_send():
    source = EA_PATH.read_text(encoding="utf-8")
    assert "datetime preSendNow = TimeCurrent();" in source
    assert "preSendNow - SignalGeneratedAt > MaxSignalAgeSeconds" in source
    assert "SignalExpiresAt <= preSendNow" in source
    assert "preSendLotStep" in source
    assert "AccountFreeMarginCheck(Symbol(), command, VolumeLots) <= 0" in source
    assert "finalRiskMoney" in source


def test_demo_ea_uses_atomic_claim_before_durable_signal_lock():
    source = EA_PATH.read_text(encoding="utf-8")
    assert 'string claimName = "IMI_DEMO_CLAIM_" + SignalId;' in source
    assert "GlobalVariableTemp(claimName)" in source
    assert "GlobalVariableSetOnCondition(claimName" in source
    assert "GlobalVariableSet(lockName" in source
