from datetime import datetime, timezone, timedelta
import pytest

from app.research.preregistration import PreregistrationRegistry, normalize_protocol, evaluate_protocol


def make_snapshot(source="TWELVEDATA_FX",n=500):
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    candles=[]
    price=1.1
    for i in range(n):
        drift=0.000025 if (i//80)%2==0 else -0.000018
        close=price*(1+drift)
        candles.append({"timestamp":(start+timedelta(minutes=5*i)).isoformat(),
            "open":price,"high":max(price,close)*1.0001,
            "low":min(price,close)*0.9999,"close":close})
        price=close
    import hashlib,json
    checksum=hashlib.sha256(json.dumps(candles,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"snapshot_id":"snap-protocol-001","checksum_sha256":checksum,
        "symbol":"EURUSD","timeframe":"M5","source":source,
        "source_timestamp":candles[-1]["timestamp"],"candles":candles}


def protocol(snapshot,**overrides):
    row={
        "protocol_id":"protocol-001","family":"SCALP","symbol":"EURUSD",
        "timeframe":"M5","snapshot_id":snapshot["snapshot_id"],
        "hypothesis":"Short-horizon momentum continuation persists after declared costs.",
        "primary_metric":"NET_EXPECTANCY_BPS",
        "parameter_candidates":[{"fast":3,"slow":8},{"fast":4,"slow":12}],
        "holdout_fraction":0.25,
        "costs_bps":{"spread_bps":0.5,"commission_bps":0.2,
            "slippage_bps":0.2,"swap_bps":0.0},
        "min_oos_trades":30,"correction_family_id":"EURUSD-M5-SCALP-SET-1",
    }
    row.update(overrides)
    return row


def test_preregistration_freezes_config_and_prevents_reuse_with_changes(tmp_path):
    snap=make_snapshot()
    store=PreregistrationRegistry(str(tmp_path/"protocol.sqlite3"))
    first=store.register(protocol(snap),snap)
    same=store.register(protocol(snap),snap)
    assert first["status"]=="PRE_REGISTERED_FINAL_HOLDOUT_LOCKED"
    assert same["status"]=="ALREADY_PREREGISTERED"
    with pytest.raises(ValueError,match="different frozen"):
        store.register(protocol(snap,hypothesis="A different hypothesis that changes the registered experiment."),
                       snap)


def test_preregistration_rejects_synthetic_sources_and_snapshot_mismatch():
    synthetic=make_snapshot("synthetic-fixture")
    with pytest.raises(ValueError,match="synthetic"):
        normalize_protocol(protocol(synthetic),synthetic)
    snap=make_snapshot()
    with pytest.raises(ValueError,match="snapshot_id"):
        normalize_protocol(protocol(snap,snapshot_id="other"),snap)


def test_protocol_requires_all_costs_and_locked_candidate_grid():
    snap=make_snapshot()
    with pytest.raises(ValueError,match="all four cost"):
        normalize_protocol(protocol(snap,costs_bps={"spread_bps":1}),snap)
    with pytest.raises(ValueError,match="parameter_candidates"):
        normalize_protocol(protocol(snap,parameter_candidates=[]),snap)


def test_final_holdout_is_not_used_for_parameter_selection_and_result_is_one_shot(tmp_path):
    snap=make_snapshot()
    store=PreregistrationRegistry(str(tmp_path/"protocol.sqlite3"))
    store.register(protocol(snap),snap)
    result=store.evaluate_once("protocol-001",snap)
    repeated=store.evaluate_once("protocol-001",snap)
    assert result["parameter_selection_used_final_holdout"] is False
    assert result["final_holdout_evaluated_once"] is True
    assert repeated["status"]=="ALREADY_EVALUATED_IMMUTABLE"
    assert result["snapshot_checksum_sha256"]==snap["checksum_sha256"]


def test_evaluation_rejects_changed_snapshot_checksum(tmp_path):
    snap=make_snapshot()
    store=PreregistrationRegistry(str(tmp_path/"protocol.sqlite3"))
    store.register(protocol(snap),snap)
    changed=dict(snap)
    changed["checksum_sha256"]="0"*64
    with pytest.raises(ValueError,match="checksum"):
        store.evaluate_once("protocol-001",changed)


def test_holm_correction_is_reported_across_registered_hypotheses(tmp_path):
    snap=make_snapshot()
    store=PreregistrationRegistry(str(tmp_path/"protocol.sqlite3"))
    store.register(protocol(snap),snap)
    store.evaluate_once("protocol-001",snap)
    report=store.holm_audit("EURUSD-M5-SCALP-SET-1")
    assert report["method"]=="HOLM_BONFERRONI"
    assert report["completed_hypotheses"]==1
    assert report["promotion"]=="DISABLED"
