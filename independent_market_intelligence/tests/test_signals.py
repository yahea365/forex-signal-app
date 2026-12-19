import pytest
from app.signals import SignalStore

def test_directional_signal_requires_valid_data(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    item={"family":"SCALP","symbol":"EURUSD","direction":"BUY","data_status":"UNVERIFIED"}
    with pytest.raises(ValueError): store.add(item)

def test_wait_signal_is_recorded_without_fake_price(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    item=store.add({"family":"SWING","symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA"})
    assert item["status"]=="WAIT"
    assert item["reference_price"] is None

def test_four_families_are_separate(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
        store.add({"family":family,"symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA"})
    assert len(store.list())==4
