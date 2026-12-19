from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from app.main import app


def market_rows():
    start = datetime(2026, 12, 19, 8, tzinfo=timezone.utc)
    rows = []
    price = 1.08
    for i in range(80):
        close = price * (1 + 0.0001 * i)
        open_ = price * (1 + 0.0001 * max(0, i - 1))
        rows.append({
            "timestamp": (start + timedelta(minutes=5*i)).isoformat(),
            "open": open_, "high": max(open_, close)*1.0002,
            "low": min(open_, close)*0.9998, "close": close,
        })
    return rows


def test_central_brain_api_is_shadow_only_and_returns_all_families():
    client = TestClient(app)
    response = client.post("/api/research/central-brain", json={
        "snapshots": {"EURUSD": market_rows()}, "max_candidates": 4
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["trading"] == "DISABLED"
    assert payload["adaptive_memory_context"]["mode"] == "ADAPTIVE_DIRECTIONAL_MEMORY_SHADOW_ONLY"
    assert payload["adaptive_memory_policy"].startswith("READ_ONLY_CONTEXT")
    assert payload["session_tool_audit_context"]["switch_authorized"] is False
    assert payload["final_decision_self_audit"]["scope"] == "IMI_FINAL_EVIDENCE_ARBITER_ONLY"
    assert payload["final_decision_self_audit"]["promotion"] == "DISABLED"
    assert payload["tool_selection_policy"].startswith("READ_ONLY_RESEARCH_ADVISORY")
    assert len(payload["family_assessments"]) == 4
    assert payload["final_decision_engine"]["decision_count"] == 4
    reversal_assessment = next(
        item for item in payload["family_assessments"]
        if item["family"] == "FUTURE_TURNING_POINT"
    )
    assert reversal_assessment["reversal_evidence"]["provenance"] == "SAME_POINT_IN_TIME_OHLC_SNAPSHOT"
    reversal_decision = next(
        item for item in payload["final_decision_engine"]["decisions"]
        if item["family"] == "FUTURE_TURNING_POINT"
    )
    assert reversal_decision["technical_consistency"]["directional_match_required"] is False
    assert reversal_decision["reversal_evidence"]["status"] == "OBSERVED_PROXY_NOT_VALIDATED_REVERSAL"
    assert payload["final_decision_engine"]["execution"] == "DISABLED"
    assert payload["final_decision_engine"]["delivery"] == "DISABLED"
    assert all(item["research_verdict"] == "RESEARCH_CANDIDATE"
               for item in payload["selected_research_candidates"])
    assert payload["candidate_budget"]["selected"] == len(payload["selected_research_candidates"])
    assert payload["candidate_supply_quality_monitor"]["passed_final_arbiter_before_budget"] >= len(payload["selected_research_candidates"])
    assert payload["promotion"] == "DISABLED"
    assert len(payload["specialist_reports"]["EURUSD"]) == 6
    assert payload["specialist_reports"]["EURUSD"][1]["status"] == "EVIDENCE_PENDING"


def test_central_brain_api_rejects_bad_symbol():
    client = TestClient(app)
    response = client.post("/api/research/central-brain", json={
        "snapshots": {"AUDUSD": market_rows()}
    })
    assert response.status_code == 422


def recent_market_rows():
    start=datetime.now(timezone.utc)-timedelta(minutes=5*80)
    rows=[]
    price=1.08
    for i in range(80):
        close=price*(1+0.0001*i)
        open_=price*(1+0.0001*max(0,i-1))
        rows.append({
            "timestamp":(start+timedelta(minutes=5*i)).isoformat(),
            "open":open_,"high":max(open_,close)*1.0002,
            "low":min(open_,close)*0.9998,"close":close,
        })
    return rows


def test_final_brain_issue_persists_all_four_family_decisions_for_self_audit():
    client=TestClient(app)
    rows=recent_market_rows()
    response=client.post("/api/research/central-brain/issue",json={
        "snapshots":{"EURUSD":rows},
        "snapshot_metadata":{"EURUSD":{
            "data_source":"verified-fixture-source-for-test",
            "data_version":"test-v1","timeframe":"M5",
            "source_timestamp":rows[-1]["timestamp"],
            "snapshot_id":"issue-self-audit-test-001",
        }},
        "max_source_age_seconds":900,
    })
    assert response.status_code==200, response.json()
    body=response.json()
    assert body["research_need_monitor"]["trigger"]=="MARKET_CONTEXT_FORECAST_ISSUANCE"
    assert body["research_need_monitor"]["report"]["mode"]=="DETERMINISTIC_RESEARCH_NEED_DETECTION"
    assert body["research_need_monitor"]["automatic_promotion"]=="DISABLED"
    assert body["issued_forecasts"]["submitted"]==4
    assert body["issued_forecasts"]["inserted"]==4
    repeated=client.post("/api/research/central-brain/issue",json={
        "snapshots":{"EURUSD":rows},
        "snapshot_metadata":{"EURUSD":{
            "data_source":"verified-fixture-source-for-test",
            "data_version":"test-v1","timeframe":"M5",
            "source_timestamp":rows[-1]["timestamp"],
            "snapshot_id":"issue-self-audit-test-001",
        }},
        "max_source_age_seconds":900,
    })
    assert repeated.status_code==200, repeated.json()
    assert repeated.json()["issued_forecasts"]["submitted"]==4
    assert repeated.json()["issued_forecasts"]["inserted"]==0
    assert {row["forecast_id"] for row in repeated.json()["issued_forecasts"]["records"]} == {
        row["forecast_id"] for row in body["issued_forecasts"]["records"]
    }
    forecasts=client.get("/api/research/forecast-ledger").json()["forecasts"]
    issued=[row for row in forecasts if row["input_provenance"].get("snapshot_id")=="issue-self-audit-test-001"]
    assert len(issued)==4
    assert {row["family"] for row in issued}=={
        "SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}
    by_family={row["family"]:row for row in issued}
    assert by_family["SCALP"]["horizon_bars"]==3
    assert by_family["SWING"]["horizon_bars"]==48
    assert by_family["MULTI_DAY"]["horizon_bars"]==576
    assert by_family["FUTURE_TURNING_POINT"]["horizon_bars"]==12
    assert body["issued_forecasts"]["horizon_policy"]=="FAMILY_DURATION_TARGETS_NORMALIZED_TO_INPUT_TIMEFRAME"
    assert all(row["decision_owner"]=="IMI_FINAL_EVIDENCE_ARBITER" for row in issued)
    assert all(row["specialist_id"]=="IMI_FINAL_EVIDENCE_ARBITER" for row in issued)
    assert all(row["specialist_abstained"] is (row["expected_path_direction"] is None)
               for row in issued)
    future_start=datetime.now(timezone.utc)+timedelta(minutes=5)
    future=[]
    price=1.09
    for i in range(576):
        next_price=price*(1+0.000001*(i+1))
        future.append({
            "timestamp":(future_start+timedelta(minutes=5*i)).isoformat(),
            "open":price,"high":next_price*1.0001,
            "low":price*0.9999,"close":next_price,
        })
        price=next_price
    for forecast in issued:
        closed=client.post("/api/research/forecast-ledger/close",json={
            "forecast_id":forecast["forecast_id"],"future_candles":future,
        })
        assert closed.status_code==200, closed.json()
        assert closed.json()["research_need_monitor"]["trigger"]=="CLOSED_FORECAST_PATH_OUTCOME"
        assert closed.json()["research_need_monitor"]["trading_win_rate"]=="NOT_INFERRED"
    audit=client.get("/api/research/final-decision-audit?min_sample=30")
    assert audit.status_code==200
    assert audit.json()["scope"]=="IMI_FINAL_EVIDENCE_ARBITER_ONLY"
    assert audit.json()["specialist_activity_group_count"]>=4
    assert body["signal_delivery"]=="DISABLED"
    assert body["trade_execution"]=="DISABLED"


def test_final_brain_issue_rejects_stale_market_snapshots():
    client=TestClient(app)
    rows=market_rows()
    response=client.post("/api/research/central-brain/issue",json={
        "snapshots":{"EURUSD":rows},
        "snapshot_metadata":{"EURUSD":{
            "data_source":"fixture","data_version":"v1","timeframe":"M5",
            "source_timestamp":rows[-1]["timestamp"],"snapshot_id":"stale-test-001",
        }},
        "max_source_age_seconds":60,
    })
    assert response.status_code==422
