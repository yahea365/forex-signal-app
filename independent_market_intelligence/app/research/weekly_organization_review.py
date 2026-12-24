"""Weekly whole-organization quality audit report builder."""
from __future__ import annotations
from datetime import datetime,timezone

def build_weekly_organization_review(*,nightly_reports:list[dict],family_health:dict,
                                     tool_index:dict,invention_queue:list[dict],
                                     ai_gateway_status:str,market_data_status:str) -> dict:
    weak_families=[]; volume_gaps=[]
    for family,result in family_health.items():
        wr=result.get("matured_win_rate_pct")
        n=int(result.get("matured_sample_size",0))
        expectancy=result.get("net_expectancy_r")
        if n>=30 and (wr is None or wr<70 or expectancy is None or expectancy<=0):
            weak_families.append({"family":family,"sample_size":n,"win_rate_pct":wr,
                                  "net_expectancy_r":expectancy,"action":"ROOT_CAUSE_REVIEW"})
        issued=int(result.get("issued_count",0)); target=int(result.get("daily_target",0))
        if issued<target: volume_gaps.append({"family":family,"issued":issued,"target":target,
                                               "shortfall":target-issued})
    qualified_tools=[r for r in tool_index.get("records",[]) if r.get("eligible_for_specialist_routing")]
    return {"report_type":"IMI_WEEKLY_ORGANIZATION_QUALITY_REVIEW",
        "generated_at":datetime.now(timezone.utc).isoformat(),"status":"REPORT_BUILT",
        "nightly_reports_included":len(nightly_reports),"family_health":family_health,
        "weak_families":weak_families,"volume_gaps":volume_gaps,
        "qualified_context_tools":qualified_tools,"invention_pipeline":invention_queue,
        "external_ai_gateway_status":ai_gateway_status,"market_data_status":market_data_status,
        "organization_actions":["review_each_underperforming_family","repair_or_recalibrate_tools_in_sandbox",
            "retire_only_after_independent_evaluation","propose_new_models_science_indicators_or_data_tools",
            "check_data_provenance_leakage_oos_costs_reproducibility_and_failure_modes",
            "chief_approves_or_rejects_each_change","publish_volume_and_quality_gap_report"],
        "recipients":["CHIEF_DECISION_ENGINEER","EXTERNAL_AI_ADVISOR"],
        "auto_tool_retirement":False,"auto_invention_adoption":False,"live_execution_enabled":False}
