from datetime import datetime, timezone, timedelta
from app.data.snapshot_registry import SnapshotRegistry
from app.research.registry import ExperimentRegistry
from app.research.nightly_evaluator import run_nightly_snapshot_evaluations

def add_snapshot(store):
    start=datetime(2026,1,1,tzinfo=timezone.utc); candles=[]; price=1.1
    for i in range(240):
        close=price*(1.0001 + (0.0002 if i%7<4 else -0.0001))
        candles.append({"timestamp":(start+timedelta(minutes=5*i)).isoformat(),
            "open":price,"high":max(price,close)*1.0002,"low":min(price,close)*0.9998,"close":close})
        price=close
    store.save({"snapshot_id":"nightly-test","symbol":"EURUSD","timeframe":"M5",
        "source":"synthetic-test-fixture","source_timestamp":"2026-12-19T10:00:00Z","candles":candles})

def configure_costs(monkeypatch):
    for key,value in {"SPREAD_BPS":"1","COMMISSION_BPS":"0.5",
        "SLIPPAGE_BPS":"1","SWAP_BPS":"0.5"}.items():
        monkeypatch.setenv("IMI_"+key,value)

def test_nightly_evaluator_runs_each_family_once(tmp_path,monkeypatch):
    snapshots=SnapshotRegistry(str(tmp_path/"snapshots.db"))
    experiments=ExperimentRegistry(str(tmp_path/"experiments.db"))
    add_snapshot(snapshots); configure_costs(monkeypatch)
    first=run_nightly_snapshot_evaluations(snapshots,experiments)
    assert first["evaluated"]==4
    assert first["promotion"]=="DISABLED"
    second=run_nightly_snapshot_evaluations(snapshots,experiments)
    assert second["evaluated"]==0
    assert second["already_evaluated"]==4

def test_nightly_evaluator_fails_closed_without_costs(tmp_path,monkeypatch):
    for key in ("SPREAD_BPS","COMMISSION_BPS","SLIPPAGE_BPS","SWAP_BPS"):
        monkeypatch.delenv("IMI_"+key,raising=False)
    snapshots=SnapshotRegistry(str(tmp_path/"snapshots.db"))
    experiments=ExperimentRegistry(str(tmp_path/"experiments.db"))
    result=run_nightly_snapshot_evaluations(snapshots,experiments)
    assert result["status"]=="SKIPPED_COST_MODEL_NOT_CONFIGURED"
    assert result["evaluated"]==0


def test_nightly_evaluator_rechecks_snapshot_when_cost_model_changes(tmp_path, monkeypatch):
    snapshots=SnapshotRegistry(str(tmp_path/"snapshots-cost.db"))
    experiments=ExperimentRegistry(str(tmp_path/"experiments-cost.db"))
    add_snapshot(snapshots)
    configure_costs(monkeypatch)
    first=run_nightly_snapshot_evaluations(snapshots,experiments)
    assert first["evaluated"]==4

    monkeypatch.setenv("IMI_SPREAD_BPS","2")
    second=run_nightly_snapshot_evaluations(snapshots,experiments)
    assert second["evaluated"]==4
    assert second["already_evaluated"]==0

    third=run_nightly_snapshot_evaluations(snapshots,experiments)
    assert third["evaluated"]==0
    assert third["already_evaluated"]==4
