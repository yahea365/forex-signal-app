"""Governance contract for IMI's autonomous quantitative research organization."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import time
from enum import StrEnum
from typing import Final

class FamilyId(StrEnum):
    SCALP="SCALP"
    SWING="SWING"
    MULTI_DAY="MULTI_DAY"
    FUTURE_TURNING_POINT="FUTURE_TURNING_POINT"
    EXTERNAL_AI="EXTERNAL_AI"

class CandidateState(StrEnum):
    RESEARCH_ONLY="RESEARCH_ONLY"
    FAMILY_MANAGER_APPROVED="FAMILY_MANAGER_APPROVED"
    CHIEF_PENDING="CHIEF_PENDING"
    CHIEF_APPROVED="CHIEF_APPROVED"
    ORGANIZATION_OUTPUT="ORGANIZATION_OUTPUT"
    REJECTED="REJECTED"
    NEEDS_MORE_EVIDENCE="NEEDS_MORE_EVIDENCE"

@dataclass(frozen=True)
class FamilyMandate:
    family: FamilyId
    manager_role: str
    horizon: str
    analysis_roles: tuple[str,...]
    required_risk_fields: tuple[str,...]
    can_submit_signal: bool
    advisory_only: bool=False
    output_index: str|None=None

COMMON_ANALYSIS: Final=(
    "verified_price_action_and_market_structure","technical_indicator_confluence",
    "candlestick_and_wave_formation","multi_timeframe_chart_scanner",
    "fundamental_macro_calendar","high_impact_news_event_risk",
    "dxy_and_cross_asset_context","market_data_quality_provenance",
    "entry_stop_target_risk_engine","counterargument_uncertainty_review",
)
FAMILY_MANDATES: Final={
 FamilyId.SCALP:FamilyMandate(FamilyId.SCALP,"Scalp Family Manager","intraday",COMMON_ANALYSIS,("entry","stop_loss","tp1","tp2","tp3","risk_reward"),True,output_index="SCALP"),
 FamilyId.SWING:FamilyMandate(FamilyId.SWING,"Swing Family Manager","multi-session",COMMON_ANALYSIS,("entry_zone","stop_loss","tp1","tp2","tp3","risk_reward"),True,output_index="SWING"),
 FamilyId.MULTI_DAY:FamilyMandate(FamilyId.MULTI_DAY,"Multi-Day Family Manager","several days",COMMON_ANALYSIS,("entry_zone","stop_loss","tp1","tp2","tp3","risk_reward"),True,output_index="MULTI_DAY"),
 FamilyId.FUTURE_TURNING_POINT:FamilyMandate(FamilyId.FUTURE_TURNING_POINT,"Turning-Point Family Manager","structural reversal",COMMON_ANALYSIS,("trigger","invalidation","entry_zone","stop_loss","tp1","tp2","tp3"),True,output_index="FUTURE_TURNING_POINT"),
 FamilyId.EXTERNAL_AI:FamilyMandate(FamilyId.EXTERNAL_AI,"External AI Family Manager","independent multi-horizon analysis",COMMON_ANALYSIS+("external_model_consensus_and_dissent","independent_candidate_generation"),("evidence_refs","provider_model_identity","as_of_timestamp","assumptions","entry","stop_loss","tp1","tp2","tp3","abstain_reason"),False,True,"AI"),
}
@dataclass(frozen=True)
class SecurityOfficeMandate:
 role_id:str="IMI-SECURITY-OFFICE-001"
 display_title:str="واحد حراست و حفاظت اطلاعات سازمان IMI"
 reports_to:str="CHIEF-DECISION-ENGINEER-001"
 independent_of_signal_families:bool=True
 responsibilities:tuple[str,...]=(
  "DATA_CLASSIFICATION_AND_LEAST_PRIVILEGE",
  "ACCESS_AUDIT_AND_PRIVILEGE_REVIEW",
  "DATA_LOSS_PREVENTION_AND_EGRESS_MONITORING",
  "SECRET_METADATA_AND_CREDENTIAL_EXPOSURE_DETECTION",
  "SECURITY_INCIDENT_TRIAGE_CONTAINMENT_AND_EVIDENCE_PRESERVATION",
  "SUPPLY_CHAIN_AND_UPDATE_INTEGRITY_REVIEW",
  "CONFIDENTIALITY_CONTROLS_FOR_AI_AND_EXTERNAL_PROVIDERS",
 )
 authorities:tuple[str,...]=(
  "READ_SECURITY_AUDIT_METADATA",
  "FLAG_OR_QUARANTINE_SUSPECTED_LEAKS",
  "REQUEST_ACCESS_REVIEW",
  "RECOMMEND_CREDENTIAL_ROTATION_AND_CONTAINMENT",
  "REPORT_INCIDENTS_DIRECTLY_TO_CHIEF",
 )
 prohibited_authorities:tuple[str,...]=(
  "APPROVE_OR_REJECT_TRADING_SIGNALS",
  "PUBLISH_SIGNALS",
  "APPROVE_OR_PROMOTE_RESEARCH_TOOLS",
  "MODIFY_STRATEGY_CODE_OR_MARKET_PARAMETERS",
  "EXECUTE_OR_AUTHORIZE_TRADES",
  "READ_SECRET_VALUES_BY_DEFAULT",
 )
SECURITY_OFFICE:Final=SecurityOfficeMandate()


@dataclass(frozen=True)
class GovernancePolicy:
 chief_role:str="Chief Decision Engineer / Organization Director"
 final_signal_approval:bool=True
 family_manager_approval_required:bool=True
 immutable_decision_log_required:bool=True
 signal_emission_enabled:bool=False
 broker_execution_enabled:bool=False
 invention_auto_promotion:bool=False
 external_ai_can_approve:bool=False
 external_ai_can_veto:bool=False
 security_office_independent:bool=True
 security_office_can_approve_signals:bool=False
 security_office_can_promote_tools:bool=False
 security_office_can_execute_trades:bool=False
 nightly_review_local_time:time=time(22,30)
 weekly_review_day:str="SUNDAY"
 weekly_review_local_time:time=time(20,0)
 ai_evaluation_frequency:str="WEEKLY_ONLY"
 nightly_review_owner:str="CHIEF"
 nightly_review_advisor:str="QWEN_OLLAMA"
 second_ai_enabled:bool=False
POLICY:Final=GovernancePolicy()

def approval_transition(state:CandidateState,*,family_manager_approved:bool=False,chief_approved:bool=False,evidence_complete:bool,chief_direct_route:bool=False)->CandidateState:
 """Four families require manager review; AI candidates route straight to Chief."""
 if not evidence_complete:return CandidateState.NEEDS_MORE_EVIDENCE
 if state in (CandidateState.REJECTED,CandidateState.ORGANIZATION_OUTPUT):return state
 if chief_direct_route:
  return CandidateState.CHIEF_APPROVED if chief_approved else CandidateState.CHIEF_PENDING
 if not family_manager_approved:return CandidateState.RESEARCH_ONLY
 return CandidateState.CHIEF_APPROVED if chief_approved else CandidateState.CHIEF_PENDING

def invention_promotion_allowed(*,independent_evaluation_passed:bool,chief_approved:bool,provenance_complete:bool,out_of_sample_evidence_complete:bool)->bool:
 """Evaluated invention is eligible for Chief decision; adoption is never automatic."""
 return all((independent_evaluation_passed,chief_approved,provenance_complete,out_of_sample_evidence_complete)) and not POLICY.invention_auto_promotion

def external_ai_advisory_scope()->tuple[str,...]:
 """AI advice is available to every family manager, Chief, need detector and inventor."""
 return ("SCALP_MANAGER","SWING_MANAGER","MULTI_DAY_MANAGER","FUTURE_TURNING_POINT_MANAGER","CHIEF","TOOL_NEED_DETECTOR","INVENTOR","INVENTION_EVALUATOR","SECURITY_OFFICE_POLICY_ADVISER")
