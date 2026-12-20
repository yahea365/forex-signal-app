from datetime import datetime, timezone, timedelta
import sqlite3
import pytest
from app.research.outcome_ledger import OutcomeLedger
from app.research.outcome_evaluator import evaluate_outcome_performance

APPROVED = "APPROVED_SOURCE_WITH_LICENSE_AND_DATASET"

def candidate(cid, scanner="scanner-v1", provenance=APPROVED):
    return {"candidate_id":cid,"family":"SCALP","engine_version":"engine-v1",
            "scanner_version":scanner,"symbol":"EURUSD","timeframe":"M5",
            "horizon_bars":1,"market_context":{"regime":"TRENDING","session":"LONDON"},
            "data_provenance":{"status":provenance}}

def outcome(cid, value, day, status="RESOLVED", provenance=APPROVED):
    exit_time=datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=day)
    return {"candidate_id":cid,"status":status,
            "net_return_bps":value if status=="RESOLVED" else None,
            "direction_correct": (value > 0) if status=="RESOLVED" else None,
            "exit_timestamp":exit_time.isoformat(),
            "outcome_data_provenance":{"status":provenance}}

def test_evaluator_reports_provenance_filtered_metrics_and_uncertainty(tmp_path):
    ledger=OutcomeLedger(str(tmp_path/"outcomes.sqlite3"))
    for i in range(40):
        cid=f"candidate-{i}"
        ledger.append("CANDIDATE_REGISTERED",cid,candidate(cid))
        ledger.append("OUTCOME_RESOLVED",cid,outcome(cid,2.0 if i%2==0 else -1.0,i%12))
    result=evaluate_outcome_performance(ledger,min_trades=30,min_independent_date_clusters=10)
    assert result["summary"]["candidate_count"]==40
    assert result["summary"]["eligible_outcome_count"]==40
    group=result["groups"][0]
    assert group["eligible_outcome_count"]==40
    assert group["hit_rate"]==pytest.approx(0.5)
    assert group["hit_rate_wilson_95_ci"][0] < 0.5 < group["hit_rate_wilson_95_ci"][1]
    assert group["mean_net_return_bps"]==pytest.approx(0.5)
    assert group["directional_accuracy"]==pytest.approx(0.5)
    assert group["independent_exit_date_clusters"]==12
    assert group["evaluation_status"]=="DESCRIPTIVE_ONLY_REQUIRES_INDEPENDENT_REVIEW"
    assert result["automatic_promotion"]=="DISABLED"

def test_evaluator_separates_pending_abstain_and_unverified_records(tmp_path):
    ledger=OutcomeLedger(str(tmp_path/"outcomes.sqlite3"))
    ledger.append("CANDIDATE_REGISTERED","resolved",candidate("resolved"))
    ledger.append("OUTCOME_RESOLVED","resolved",outcome("resolved",1.0,0))
    ledger.append("CANDIDATE_REGISTERED","abstain",candidate("abstain"))
    ledger.append("OUTCOME_RESOLVED","abstain",outcome("abstain",0.0,1,"ABSTENTION_OUTCOME_RECORDED"))
    ledger.append("CANDIDATE_REGISTERED","pending",candidate("pending"))
    ledger.append("CANDIDATE_REGISTERED","unverified",candidate("unverified",provenance="UNVERIFIED_PROVENANCE"))
    ledger.append("OUTCOME_RESOLVED","unverified",outcome("unverified",9.0,2))
    result=evaluate_outcome_performance(ledger,min_trades=1,min_independent_date_clusters=1)
    s=result["summary"]
    assert s["candidate_count"]==4 and s["pending_count"]==1
    assert s["abstention_count"]==1 and s["excluded_unverified_provenance"]==1
    assert s["eligible_outcome_count"]==1
    assert result["groups"][0]["eligible_outcome_count"]==1

def test_evaluator_keeps_scanner_versions_in_separate_groups(tmp_path):
    ledger=OutcomeLedger(str(tmp_path/"outcomes.sqlite3"))
    for cid,scanner in (("a","scanner-a"),("b","scanner-b")):
        ledger.append("CANDIDATE_REGISTERED",cid,candidate(cid,scanner))
        ledger.append("OUTCOME_RESOLVED",cid,outcome(cid,1.0,1))
    result=evaluate_outcome_performance(ledger,min_trades=1,min_independent_date_clusters=1)
    assert len(result["groups"])==2
    assert {g["scanner_version"] for g in result["groups"]}=={"scanner-a","scanner-b"}

def test_evaluator_fails_closed_when_ledger_is_tampered(tmp_path):
    ledger=OutcomeLedger(str(tmp_path/"outcomes.sqlite3"))
    ledger.append("CANDIDATE_REGISTERED","a",candidate("a"))
    with sqlite3.connect(ledger.path) as db:
        db.execute("DROP TRIGGER outcome_events_no_update")
        db.execute("UPDATE outcome_events SET payload_json='{}' WHERE seq=1")
    with pytest.raises(RuntimeError,match="integrity verification failed"):
        evaluate_outcome_performance(ledger)


def test_evaluator_retains_ambiguous_intrabar_outcomes_without_metrics(tmp_path):
    ledger=OutcomeLedger(str(tmp_path/"outcomes.sqlite3"))
    ledger.append("CANDIDATE_REGISTERED","ambiguous",candidate("ambiguous"))
    ledger.append("OUTCOME_RESOLVED","ambiguous",{
        "candidate_id":"ambiguous","status":"AMBIGUOUS_INTRABAR_UNRESOLVED",
        "reason":"OHLC cannot establish barrier ordering",
    })
    result=evaluate_outcome_performance(ledger,min_trades=1,min_independent_date_clusters=1)
    assert result["summary"]["ambiguous_count"]==1
    assert result["summary"]["eligible_outcome_count"]==0
    assert result["groups"][0]["ambiguous_count"]==1
    assert result["groups"][0]["mean_net_return_bps"] is None


def test_evaluator_keeps_distinct_outcome_protocols_in_separate_groups(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    for cid, protocol in (
        ("fixed", "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE"),
        ("bracket", "OHLC_BRACKET_CONSERVATIVE_V1"),
    ):
        item = candidate(cid)
        item["evaluation_protocol"] = protocol
        ledger.append("CANDIDATE_REGISTERED", cid, item)
        ledger.append("OUTCOME_RESOLVED", cid, outcome(cid, 1.0, 1))
    result = evaluate_outcome_performance(ledger, min_trades=1, min_independent_date_clusters=1)
    assert len(result["groups"]) == 2
    assert {group["evaluation_protocol"] for group in result["groups"]} == {
        "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE",
        "OHLC_BRACKET_CONSERVATIVE_V1",
    }


def test_evaluator_excludes_outcome_whose_resolution_protocol_conflicts_with_candidate(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    item = candidate("mismatch")
    item["evaluation_protocol"] = "OHLC_BRACKET_CONSERVATIVE_V1"
    ledger.append("CANDIDATE_REGISTERED", "mismatch", item)
    resolved = outcome("mismatch", 5.0, 1)
    resolved["resolution_method"] = "FIXED_HORIZON_FIRST_BAR_AFTER_DECISION_OPEN_TO_HORIZON_CLOSE"
    ledger.append("OUTCOME_RESOLVED", "mismatch", resolved)
    result = evaluate_outcome_performance(ledger, min_trades=1, min_independent_date_clusters=1)
    assert result["summary"]["invalid_outcome_count"] == 1
    assert result["summary"]["eligible_outcome_count"] == 0
    assert result["groups"][0]["eligible_outcome_count"] == 0
