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
    assert "AllowedDemoServer = \"\"" in source


def test_demo_ea_has_only_one_single_shot_order_send_and_idempotency_lock():
    source = EA_PATH.read_text(encoding="utf-8")
    assert source.count("OrderSend(") == 1
    assert "GlobalVariableCheck(lockName)" in source
    assert "GlobalVariableSet(lockName" in source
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
