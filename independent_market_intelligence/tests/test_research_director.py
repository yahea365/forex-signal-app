from datetime import datetime, timezone
from app.research.gates import acceptance_gates
from app.research.director import ResearchDirector
from app.audit.daily import build_daily_audit

class EmptyStore:
    def list(self, limit=500): return []

def test_all_five_gates_fail_closed():
    result=acceptance_gates({})
    assert result.approved is False
    assert len(result.reasons)==5

def test_missing_provider_never_fabricates_direction():
    result=ResearchDirector().run(symbols=("EURUSD",))
    assert len(result["items"])==4
    assert all(x["direction"]=="WAIT" for x in result["items"])
    assert all(x["data_status"]=="NO_DATA" for x in result["items"])

def test_audit_uses_berlin_timezone_and_reviews_store():
    report=build_daily_audit(EmptyStore(),datetime(2026,12,19,21,30,tzinfo=timezone.utc))
    assert report["timezone"]=="Europe/Berlin"
    assert report["scheduled_local_time"]=="22:30"
    assert report["signals_reviewed"]==0
