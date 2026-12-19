import pytest
from app.research.adaptive_tool_selection import recommend_session_tool_challengers

def row(tool,role,case,net,fold):
    return {"family":"SCALP","symbol":"EURUSD","session":"LONDON",
      "market_regime_at_issue":"TRENDING","timeframe":"M5","tool_id":tool,
      "tool_role":role,"evaluation_case_id":case,"net_return_bps":net,
      "oos_fold_id":fold,"is_oos":True,"preregistration_id":"PR-1",
      "data_snapshot_id":"SNAP-1","closed_at":"2026-12-19T10:00:00+00:00"}

def test_matched_oos_challenger_can_only_be_nominated_for_review():
    rows=[]
    for i in range(150):
        fold=f"F{i//50}"
        rows.extend([row("BASE","CHAMPION",f"C{i}",1,fold),row("NEW","CHALLENGER",f"C{i}",3,fold)])
    result=recommend_session_tool_challengers(rows)
    candidate=result["contexts"][0]["challengers"][0]
    assert candidate["matched_oos_cases"]==150
    assert candidate["shadow_review_eligible"] is True
    assert result["contexts"][0]["review_candidate"]=="NEW"
    assert result["operational_switch_authorized"] is False

def test_non_oos_and_missing_provenance_cannot_qualify():
    item=row("NEW","CHALLENGER","C1",10,"F1"); item["is_oos"]=False
    result=recommend_session_tool_challengers([item],min_sample=30)
    assert result["ignored_records"]["not_oos"]==1
    assert result["contexts"]==[]

def test_every_temporal_fold_must_show_positive_improvement():
    rows=[]
    for i in range(150):
        fold=f"F{i//50}"; delta=2 if i<100 else -1
        rows.extend([row("BASE","CHAMPION",f"C{i}",1,fold),row("NEW","CHALLENGER",f"C{i}",1+delta,fold)])
    result=recommend_session_tool_challengers(rows)
    candidate=result["contexts"][0]["challengers"][0]
    assert candidate["temporal_consistency"] is False
    assert candidate["shadow_review_eligible"] is False

def test_duplicate_case_tool_is_ignored():
    rows=[row("BASE","CHAMPION","C1",1,"F1"),row("BASE","CHAMPION","C1",1,"F1"),row("NEW","CHALLENGER","C1",2,"F1")]
    result=recommend_session_tool_challengers(rows,min_sample=30)
    assert result["ignored_records"]["duplicate_case_tool"]==1

def test_missing_champion_blocks_selection():
    result=recommend_session_tool_challengers([row("NEW","CHALLENGER","C1",2,"F1")],min_sample=30)
    assert result["contexts"][0]["status"]=="BLOCKED_AMBIGUOUS_OR_MISSING_CHAMPION"

def test_nonfinite_return_and_invalid_threshold_are_rejected_or_ignored():
    result=recommend_session_tool_challengers([row("BASE","CHAMPION","C1",float("nan"),"F1")],min_sample=30)
    assert result["ignored_records"]["incomplete"]==1
    with pytest.raises(ValueError):
        recommend_session_tool_challengers([],min_improvement_bps=float("inf"))


def test_challenger_comparisons_are_separated_by_market_session():
    rows=[]
    for i in range(120):
        fold=f"F{i//40}"
        rows.extend([row("BASE","CHAMPION",f"L{i}",1,fold),row("NEW","CHALLENGER",f"L{i}",2,fold)])
        asia_base=row("BASE","CHAMPION",f"A{i}",1,fold); asia_new=row("NEW","CHALLENGER",f"A{i}",2,fold)
        asia_base["session"]="ASIA"; asia_new["session"]="ASIA"
        rows.extend([asia_base,asia_new])
    result=recommend_session_tool_challengers(rows)
    assert result["context_count"]==2
    assert {item["context"]["session"] for item in result["contexts"]}=={"ASIA","LONDON"}
    assert all(item["operational_switch_authorized"] is False for item in result["contexts"])


def test_matched_comparison_rejects_different_source_snapshots():
    base=row("BASE","CHAMPION","CASE-1",1,"FOLD-1")
    candidate=row("NEW","CHALLENGER","CASE-1",8,"FOLD-1")
    candidate["data_snapshot_id"]="DIFFERENT-SNAPSHOT"
    result=recommend_session_tool_challengers([base,candidate],min_sample=30)
    assert result["ignored_records"]["mismatched_case_provenance"]==1
    assert result["contexts"][0]["challengers"][0]["matched_oos_cases"]==0
    assert result["contexts"][0]["review_candidate"] is None


def test_holm_correction_is_global_across_sessions_not_reset_per_context():
    rows=[]
    for session in ("LONDON","ASIA"):
        for i in range(150):
            fold=f"F{i//50}"
            base=row("BASE","CHAMPION",f"{session}-{i}",1,fold)
            challenger=row("NEW","CHALLENGER",f"{session}-{i}",3,fold)
            base["session"]=session
            challenger["session"]=session
            rows.extend([base,challenger])
    result=recommend_session_tool_challengers(rows)
    assert result["multiple_testing"] == "HOLM_BONFERRONI_ACROSS_ALL_OBSERVED_CONTEXT_TOOL_TESTS_IN_THIS_BATCH"
    assert result["multiple_testing_test_count"] == 2
    candidates=[context["challengers"][0] for context in result["contexts"]]
    assert all(item["holm_adjusted_p_value"] >= item["one_sided_p_value"] for item in candidates)
    assert max(item["holm_adjusted_p_value"] for item in candidates) > min(item["one_sided_p_value"] for item in candidates)


def test_matched_comparison_requires_same_preregistration_id():
    base=row("BASE","CHAMPION","CASE-1",1,"FOLD-1")
    candidate=row("NEW","CHALLENGER","CASE-1",8,"FOLD-1")
    candidate["preregistration_id"]="DIFFERENT-PREREGISTRATION"
    result=recommend_session_tool_challengers([base,candidate],min_sample=30)
    assert result["ignored_records"]["mismatched_case_provenance"]==1
    assert result["contexts"][0]["challengers"][0]["matched_oos_cases"]==0
    assert result["contexts"][0]["review_candidate"] is None
