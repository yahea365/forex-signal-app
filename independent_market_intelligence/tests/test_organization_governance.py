from datetime import time
from app.research.organization_governance import CandidateState, FamilyId, FAMILY_MANDATES, POLICY, approval_transition, invention_promotion_allowed, external_ai_advisory_scope

def test_fifth_family_is_advisory_only_without_signal_lane():
 assert set(FAMILY_MANDATES)==set(FamilyId)
 assert all(FAMILY_MANDATES[f].can_submit_signal for f in (FamilyId.SCALP,FamilyId.SWING,FamilyId.MULTI_DAY,FamilyId.FUTURE_TURNING_POINT))
 assert not FAMILY_MANDATES[FamilyId.EXTERNAL_AI].can_submit_signal
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].advisory_only
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].output_index is None

def test_four_families_require_manager_then_chief():
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=False,chief_approved=True,evidence_complete=True)==CandidateState.RESEARCH_ONLY
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=True,chief_approved=False,evidence_complete=True)==CandidateState.CHIEF_PENDING
 assert approval_transition(CandidateState.RESEARCH_ONLY,family_manager_approved=True,chief_approved=True,evidence_complete=True)==CandidateState.CHIEF_APPROVED

def test_ai_advisory_candidate_routes_to_chief_not_signal_index():
 assert approval_transition(CandidateState.RESEARCH_ONLY,chief_direct_route=True,chief_approved=False,evidence_complete=True)==CandidateState.CHIEF_PENDING
 assert approval_transition(CandidateState.RESEARCH_ONLY,chief_direct_route=True,chief_approved=True,evidence_complete=True)==CandidateState.CHIEF_APPROVED
 assert FAMILY_MANDATES[FamilyId.EXTERNAL_AI].output_index is None

def test_ai_consults_all_managers_and_invention_roles():
 scope=external_ai_advisory_scope()
 assert {'SCALP_MANAGER','SWING_MANAGER','MULTI_DAY_MANAGER','FUTURE_TURNING_POINT_MANAGER','CHIEF','TOOL_NEED_DETECTOR','INVENTOR','INVENTION_EVALUATOR'} <= set(scope)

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
 assert POLICY.ai_evaluation_frequency=='WEEKLY_ONLY'
 assert POLICY.nightly_review_owner=='CHIEF'
 assert POLICY.nightly_review_advisor=='SECOND_AI_PENDING'
 assert not POLICY.second_ai_enabled
