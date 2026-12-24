from app.research.session_tool_routing import build_tool_performance_index,recommend_tools

def test_tool_index_keys_pair_family_session_and_news_context():
    rows=[{"tool_id":"tool-a","family":"SCALP","symbol":"EURUSD","session_id":"EUROPE",
           "news_id":"ECB-01","outcome":"WIN" if i<20 else "LOSS","net_r":0.5 if i<20 else -1,
           "data_validated":True,"costs_validated":True} for i in range(30)]
    index=build_tool_performance_index(rows)
    item=index["records"][0]
    assert item["symbol"]=="EURUSD" and item["session_id"]=="EUROPE"
    assert item["news_id"]=="ECB-01" and item["matured_count"]==30
    assert item["eligible_for_specialist_routing"] is False # <70% and net expectancy not positive

def test_high_quality_tool_routes_only_to_exact_family_pair_session():
    rows=[{"tool_id":"tool-good","family":"SCALP","symbol":"EURUSD","session_id":"EUROPE",
           "news_id":"ECB-01","outcome":"WIN" if i<27 else "LOSS","net_r":1 if i<27 else -0.5,
           "data_validated":True,"costs_validated":True} for i in range(30)]
    index=build_tool_performance_index(rows)
    result=recommend_tools(index=index,symbol="EURUSD",family="SCALP",
                           session_id="EUROPE",news_id="ECB-01")
    assert result["routing_status"]=="SPECIALIST_TOOLS_AVAILABLE"
    assert result["recommended_tools"][0]["tool_id"]=="tool-good"
    other=recommend_tools(index=index,symbol="GBPUSD",family="SCALP",session_id="EUROPE")
    assert other["routing_status"]=="NO_CONTEXT_MATCH_USE_FAMILY_BASELINE"

def test_sparse_or_unvalidated_tool_never_gets_specialist_status():
    rows=[{"tool_id":"tool-sparse","family":"SWING","symbol":"USDJPY","session_id":"ASIA",
           "news_id":"NO_NEWS_TAG","outcome":"WIN","net_r":1,
           "data_validated":False,"costs_validated":True} for _ in range(40)]
    index=build_tool_performance_index(rows)
    assert index["records"]==[]
