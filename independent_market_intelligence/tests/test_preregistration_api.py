from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient

import app.main as main
from app.data.snapshot_registry import SnapshotRegistry
from app.research.preregistration import PreregistrationRegistry


def stored_snapshot():
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    candles=[]
    price=1.1
    for i in range(420):
        drift=0.00002 if (i//70)%2==0 else -0.000015
        close=price*(1+drift)
        candles.append({"timestamp":(start+timedelta(minutes=5*i)).isoformat(),
            "open":price,"high":max(price,close)*1.0001,
            "low":min(price,close)*0.9999,"close":close})
        price=close
    return {"snapshot_id":"api-prereg-snapshot","symbol":"EURUSD","timeframe":"M5",
        "source":"TWELVEDATA_FX","source_timestamp":candles[-1]["timestamp"],"candles":candles}


def prereg_record():
    return {
        "protocol_id":"api-protocol-001","family":"SCALP","symbol":"EURUSD",
        "timeframe":"M5","snapshot_id":"api-prereg-snapshot",
        "hypothesis":"Intraday momentum continuation retains positive net expectancy after all declared costs.",
        "primary_metric":"NET_EXPECTANCY_BPS",
        "parameter_candidates":[{"fast":3,"slow":8},{"fast":4,"slow":12}],
        "holdout_fraction":0.25,
        "costs_bps":{"spread_bps":0.5,"commission_bps":0.2,
            "slippage_bps":0.2,"swap_bps":0.0},
        "min_oos_trades":30,"correction_family_id":"API-EURUSD-SCALP-SET",
        "power_analysis":{"minimum_detectable_effect_bps":5.0,
            "expected_std_dev_bps":10.0,"target_power":0.8,
            "alpha":0.05,"design_effect":1.0},
    }


def setup_stores(monkeypatch,tmp_path):
    snapshots=SnapshotRegistry(str(tmp_path/"snapshots.sqlite3"))
    snapshots.save(stored_snapshot())
    monkeypatch.setattr(main,"SNAPSHOTS",snapshots)
    monkeypatch.setattr(main,"PREREGISTRATIONS",
        PreregistrationRegistry(str(tmp_path/"protocols.sqlite3")))


def test_api_preregister_then_run_final_holdout_only_once(monkeypatch,tmp_path):
    setup_stores(monkeypatch,tmp_path)
    client=TestClient(main.app)
    registered=client.post("/api/research/preregistration",json={"record":prereg_record()})
    assert registered.status_code==200,registered.json()
    assert registered.json()["status"]=="PRE_REGISTERED_FINAL_HOLDOUT_LOCKED"
    run=client.post("/api/research/preregistration/api-protocol-001/run")
    assert run.status_code==200,run.json()
    result=run.json()
    assert result["parameter_selection_used_final_holdout"] is False
    assert result["final_holdout_evaluated_once"] is True
    again=client.post("/api/research/preregistration/api-protocol-001/run")
    assert again.status_code==200
    assert again.json()["status"]=="ALREADY_EVALUATED_IMMUTABLE"


def test_api_preregistration_rejects_missing_snapshot_and_synthetic_source(monkeypatch,tmp_path):
    setup_stores(monkeypatch,tmp_path)
    client=TestClient(main.app)
    missing=client.post("/api/research/preregistration",json={"record":{**prereg_record(),
        "snapshot_id":"not-stored"}})
    assert missing.status_code==404
    snap=stored_snapshot()
    snap["source"]="synthetic-fixture"
    registry=SnapshotRegistry(str(tmp_path/"synthetic.sqlite3"))
    registry.save(snap)
    monkeypatch.setattr(main,"SNAPSHOTS",registry)
    rejected=client.post("/api/research/preregistration",json={"record":prereg_record()})
    assert rejected.status_code==422


def test_api_holm_audit_endpoint_is_available(monkeypatch,tmp_path):
    setup_stores(monkeypatch,tmp_path)
    client=TestClient(main.app)
    response=client.get("/api/research/preregistration/correction/API-EURUSD-SCALP-SET")
    assert response.status_code==200
    assert response.json()["method"]=="HOLM_BONFERRONI"
    assert response.json()["completed_hypotheses"]==0



def test_api_can_seal_holm_family_before_final_audit(monkeypatch,tmp_path):
    setup_stores(monkeypatch,tmp_path)
    client=TestClient(main.app)
    registered=client.post("/api/research/preregistration",json={"record":prereg_record()})
    assert registered.status_code==200,registered.json()
    sealed=client.post("/api/research/preregistration/correction/API-EURUSD-SCALP-SET/seal")
    assert sealed.status_code==200,sealed.json()
    assert sealed.json()["status"]=="SEALED"
    audit=client.get("/api/research/preregistration/correction/API-EURUSD-SCALP-SET")
    assert audit.status_code==200
    assert audit.json()["family_status"]=="SEALED"
    assert audit.json()["final_rejections_authorized"] is True
