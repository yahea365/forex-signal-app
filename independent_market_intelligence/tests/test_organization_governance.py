from datetime import time
from app.research.organization_governance import CandidateState, FamilyId, FAMILY_MANDATES, POLICY, approval_transition, invention_promotion_allowed

def test_five_families_exist_and_external_ai_is_advisory_only():
    assert set(FAMILY_MANDATES) == set(FamilyId)
    assert all(FAMILY_MANDATES[f].can_emit_signal for f in list(FamilyId)[:4])
    ai = FAMILY_MANDATES[FamilyId.EXTERNAL_AI]
    assert not ai.can_emit_signal and ai.external_advice_only

def test_family_manager_then_chief_is_required():
    assert approval_transition(CandidateState.RESEARCH_ONLY, family_manager_approved=False, chief_approved=True, evidence_complete=True) == CandidateState.RESEARCH_ONLY
    assert approval_transition(CandidateState.RESEARCH_ONLY, family_manager_approved=True, chief_approved=False, evidence_complete=True) == CandidateState.FAMILY_MANAGER_APPROVED
    assert approval_transition(CandidateState.RESEARCH_ONLY, family_manager_approved=True, chief_approved=True, evidence_complete=True) == CandidateState.CHIEF_APPROVED

def test_missing_evidence_and_terminal_states_are_fail_closed():
    assert approval_transition(CandidateState.RESEARCH_ONLY, family_manager_approved=True, chief_approved=True, evidence_complete=False) == CandidateState.NEEDS_MORE_EVIDENCE
    assert approval_transition(CandidateState.REJECTED, family_manager_approved=True, chief_approved=True, evidence_complete=True) == CandidateState.REJECTED
    assert not POLICY.signal_emission_enabled and not POLICY.broker_execution_enabled

def test_invention_needs_independent_eval_chief_and_oos_provenance():
    args = dict(independent_evaluation_passed=True, chief_approved=True, provenance_complete=True, out_of_sample_evidence_complete=True)
    assert invention_promotion_allowed(**args)
    assert not invention_promotion_allowed(**{**args, 'chief_approved': False})
    assert not invention_promotion_allowed(**{**args, 'out_of_sample_evidence_complete': False})

def test_review_offices_have_requested_schedule():
    assert POLICY.nightly_review_local_time == time(22, 30)
    assert POLICY.weekly_review_day == 'SUNDAY'
