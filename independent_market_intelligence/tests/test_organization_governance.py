from datetime import time
from app.research.organization_governance import CandidateState, FamilyId, FAMILY_MANDATES, POLICY, approval_transition, invention_promotion_allowed, external_ai_advisory_scope

def test_four_signal_families_and_ai_has_advisory_candidate_lane():
 assert set(FAMILY_MANDATES)==set(FamilyId)
 assert all(FAMILY_MANDATES[f].can_submit_signal for f in FamilyId if f != FamilyId.EXTERNAL_AI)
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].can_submit_signal is False
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].advisory_only is True
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].output_index=='AI'

def test_four_families_require_manager_then_chief():
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=False,chief_approved=True,evidence_complete=True)==CandidateState.RESEARCH_ONLY
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=True,chief_approved=False,evidence_complete=True)==CandidateState.CHIEF_PENDING
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=True,chief_approved=True,evidence_complete=True)==CandidateState.CHIEF_APPROVED

def test_ai_candidate_routes_directly_to_chief_and_ai_index():
 assert approval_transition(CandidateState.RESEARCH_ONLY,chief_direct_route=True,chief_approved=False,evidence_complete=True)==CandidateState.CHIEF_PENDING
 assert approval_transition(CandidateState.RESEARCH_ONLY,chief_direct_route=True,chief_approved=True,evidence_complete=True)==CandidateState.CHIEF_APPROVED
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].output_index=='AI'

def test_ai_consults_all_managers_and_invention_roles():
 scope=external_ai_advisory_scope()
 assert {'SCALP_MANAGER','SWING_MANAGER','MULTI_DAY_MANAGER','FUTURE_TURNING_POINT_MANAGER','CHIEF','TOOL_NEED_DETECTOR','INVENTOR','INVENTION_EVALUATOR','SECURITY_OFFICE_POLICY_ADVISER'} <= set(scope)

def test_missing_evidence_and_terminal_states_fail_closed():
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=True,chief_approved=True,evidence_complete=False)==CandidateState.NEEDS_MORE_EVIDENCE
 assert approval_transition(CandidateState.REJECTED,family_manager_approved=True,chief_approved=True,evidence_complete=True)==CandidateState.REJECTED
 assert not POLICY.signal_emission_enabled and not POLICY.broker_execution_enabled

def test_invention_needs_eval_chief_oos_provenance():
 args=dict(independent_evaluation_passed=True,chief_approved=True,provenance_complete=True,out_of_sample_evidence_complete=True)
 assert invention_promotion_allowed(**args)
 assert not invention_promotion_allowed(**{**args,'chief_approved':False})
 assert not invention_promotion_allowed(**{**args,'out_of_sample_evidence_complete':False})

def test_review_schedule():
 assert POLICY.nightly_review_local_time==time(22,30)
 assert POLICY.weekly_review_day=='SUNDAY'


def test_security_office_is_independent_and_has_no_signal_or_trading_authority():
 from app.research.organization_governance import SECURITY_OFFICE
 assert SECURITY_OFFICE.independent_of_signal_families is True
 assert SECURITY_OFFICE.reports_to == "CHIEF-DECISION-ENGINEER-001"
 assert "DATA_LOSS_PREVENTION_AND_EGRESS_MONITORING" in SECURITY_OFFICE.responsibilities
 assert "ACCESS_AUDIT_AND_PRIVILEGE_REVIEW" in SECURITY_OFFICE.responsibilities
 assert "APPROVE_OR_REJECT_TRADING_SIGNALS" in SECURITY_OFFICE.prohibited_authorities
 assert "EXECUTE_OR_AUTHORIZE_TRADES" in SECURITY_OFFICE.prohibited_authorities
 assert POLICY.security_office_can_approve_signals is False
 assert POLICY.security_office_can_execute_trades is False



def test_chief_nightly_and_weekly_local_ai_review_schedule():
 assert POLICY.nightly_review_local_time == time(22, 30)
 assert POLICY.nightly_review_owner == "CHIEF"
 assert POLICY.nightly_review_advisor == "QWEN_OLLAMA"
 assert POLICY.weekly_review_day == "SUNDAY"
 assert POLICY.ai_evaluation_frequency == "WEEKLY_ONLY"
 assert POLICY.second_ai_enabled is False
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].output_index == "AI"
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].can_submit_signal is False
