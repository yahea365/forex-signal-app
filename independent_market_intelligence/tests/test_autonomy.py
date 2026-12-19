from datetime import datetime, timezone
from app.research.autonomy import run_autonomous_review

class SampleSignals:
    def list(self,limit=500):
        rows=[]
        for _ in range(4): rows.append({"family":"SCALP","status":"HIT_SL"})
        for _ in range(6): rows.append({"family":"SCALP","status":"HIT_TP"})
        return rows

class EmptyExperiments:
    def list(self,limit=500): return []

def test_nightly_autonomy_creates_only_isolated_plans(tmp_path):
    now=datetime(2026,12,19,21,30,tzinfo=timezone.utc)
    report=run_autonomous_review(SampleSignals(),EmptyExperiments(),tmp_path,now)
    assert report["proposals_created"]==4
    assert report["families"]["SCALP"]["action"]=="INVESTIGATE_WEAKNESS"
    assert "No production strategy or source code was modified." in report["guardrails"]
    again=run_autonomous_review(SampleSignals(),EmptyExperiments(),tmp_path,now)
    assert again["proposals_created"]==4
    assert len(list((tmp_path/"proposals").glob("*.json")))==4
