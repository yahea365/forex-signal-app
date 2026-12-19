from datetime import datetime, timezone, timedelta
import pytest

from app.research.preregistration import (PreregistrationRegistry, normalize_protocol, evaluate_protocol, calculate_required_sample_size)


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
        "power_analysis":{"minimum_detectable_effect_bps":5.0,
            "expected_std_dev_bps":10.0,"target_power":0.8,
            "alpha":0.05,"design_effect":1.0},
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


def test_holm_correction_includes_registered_but_unrun_hypotheses(tmp_path):
    snap=make_snapshot()
    store=PreregistrationRegistry(str(tmp_path/"protocol.sqlite3"))
    store.register(protocol(snap),snap)
    second=protocol(snap,protocol_id="protocol-002",
        hypothesis="A second preregistered momentum hypothesis with a distinct frozen candidate grid.",
        parameter_candidates=[{"fast":5,"slow":15}])
    store.register(second,snap)
    store.evaluate_once("protocol-001",snap)
    report=store.holm_audit("EURUSD-M5-SCALP-SET-1")
    assert report["method"]=="HOLM_BONFERRONI"
    assert report["registered_hypotheses"]==2
    assert report["completed_hypotheses"]==1
    assert report["pending_hypotheses"]==1
    assert any(row["status"]=="REGISTERED_NOT_RUN" for row in report["results"])
    assert report["promotion"]=="DISABLED"


def test_development_partition_must_support_candidate_selection():
    snap=make_snapshot(n=300)
    record=protocol(snap,family="MULTI_DAY",holdout_fraction=0.4,
        parameter_candidates=[{"fast":10,"slow":30}])
    normalized=normalize_protocol(record,snap)
    with pytest.raises(ValueError,match="development partition"):
        evaluate_protocol(normalized,snap)


def test_holm_audit_counts_all_registered_hypotheses_in_large_family(tmp_path):
    snap=make_snapshot()
    store=PreregistrationRegistry(str(tmp_path/"protocol.sqlite3"))
    for i in range(7):
        row=protocol(snap,protocol_id=f"family-{i}",
            correction_family_id="LARGE-FAMILY",
            hypothesis=f"Frozen hypothesis number {i} for this multiple testing family.")
        store.register(row,snap)
    report=store.holm_audit("LARGE-FAMILY")
    assert report["registered_hypotheses"]==7
    assert report["pending_hypotheses"]==7
    assert all(item["raw_p_value"]==1.0 for item in report["results"])



def test_holm_family_must_be_sealed_before_final_rejections_and_registration_closes(tmp_path):
    snap = make_snapshot()
    store = PreregistrationRegistry(str(tmp_path / "protocol.sqlite3"))
    first = protocol(snap, protocol_id="sealed-001",
                     correction_family_id="SEALED-FAMILY")
    store.register(first, snap)
    store.evaluate_once("sealed-001", snap)

    open_report = store.holm_audit("SEALED-FAMILY")
    assert open_report["family_status"] == "OPEN_NOT_FINAL"
    assert open_report["final_rejections_authorized"] is False
    assert all(not row["reject_null_at_0_05"] for row in open_report["results"])

    sealed = store.seal_correction_family("SEALED-FAMILY")
    assert sealed["status"] == "SEALED"
    assert sealed["hypothesis_count"] == 1
    assert sealed["registration"] == "CLOSED"
    assert store.seal_correction_family("SEALED-FAMILY")["status"] == "ALREADY_SEALED"

    final_report = store.holm_audit("SEALED-FAMILY")
    assert final_report["family_status"] == "SEALED"
    assert final_report["final_rejections_authorized"] is True
    assert final_report["manifest_sha256"] == sealed["manifest_sha256"]

    late = protocol(snap, protocol_id="sealed-002",
                    correction_family_id="SEALED-FAMILY",
                    hypothesis="A late hypothesis must not enter a sealed correction family.")
    with pytest.raises(ValueError, match="family is sealed"):
        store.register(late, snap)


def test_cannot_seal_empty_holm_family(tmp_path):
    store = PreregistrationRegistry(str(tmp_path / "protocol.sqlite3"))
    with pytest.raises(ValueError, match="empty correction family"):
        store.seal_correction_family("NO-HYPOTHESES")



def test_power_analysis_calculates_conservative_minimum_sample_and_records_assumptions():
    result = calculate_required_sample_size(
        minimum_detectable_effect_bps=5.0,
        expected_std_dev_bps=10.0,
        target_power=0.8,
        alpha=0.05,
        design_effect=1.5,
    )
    assert result["method"] == "TWO_SIDED_NORMAL_APPROXIMATION"
    assert result["required_observations"] >= result["independent_observations_before_inflation"]
    assert result["required_observations"] == __import__("math").ceil(
        result["independent_observations_before_inflation"] * 1.5
    )
    assert "does not correct multiple testing" in result["limitations"]


@pytest.mark.parametrize("kwargs", [
    {"minimum_detectable_effect_bps": 0, "expected_std_dev_bps": 10},
    {"minimum_detectable_effect_bps": 5, "expected_std_dev_bps": 0},
    {"minimum_detectable_effect_bps": 5, "expected_std_dev_bps": 10, "target_power": 1.0},
    {"minimum_detectable_effect_bps": 5, "expected_std_dev_bps": 10, "alpha": 0.0},
    {"minimum_detectable_effect_bps": 5, "expected_std_dev_bps": 10, "design_effect": 0.5},
])
def test_power_analysis_rejects_invalid_planning_assumptions(kwargs):
    with pytest.raises(ValueError):
        calculate_required_sample_size(**kwargs)


def test_preregistered_protocol_freezes_power_analysis_and_reports_oos_adequacy():
    snap = make_snapshot()
    normalized = normalize_protocol(protocol(snap), snap)
    assert normalized["power_analysis"]["required_observations"] > 0
    result = evaluate_protocol(normalized, snap)
    assert result["power_analysis"]["observed_oos_trades"] == result["final_holdout_trade_count"]
    assert result["evidence"]["planned_power_sample_achieved"] == result["power_analysis"]["sample_size_adequate"]
