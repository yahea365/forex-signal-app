import pytest
from app.signals import SignalStore

def test_directional_signal_requires_valid_data_and_provenance(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    item={"family":"SCALP","symbol":"EURUSD","direction":"BUY","data_status":"VALID"}
    with pytest.raises(ValueError):store.add(item)
    item.update(source="approved-feed",source_timestamp="2026-12-19T10:00:00Z",snapshot_id="snap-001")
    assert store.add(item)["status"]=="ACTIVE"

def test_wait_signal_is_recorded_without_fabricated_price(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    item=store.add({"family":"SWING","symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA"})
    assert item["status"]=="WAIT" and item["reference_price"] is None

def test_four_families_are_separate(tmp_path):
    store=SignalStore(str(tmp_path/"s.db"))
    for family in ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"):
        store.add({"family":family,"symbol":"EURUSD","direction":"WAIT","data_status":"NO_DATA"})
    assert len(store.list())==4
