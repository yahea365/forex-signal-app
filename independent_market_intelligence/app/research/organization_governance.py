"""Governance contract for the IMI autonomous research organization.

This module describes decision authority, signal-family roles, invention lifecycle,
and scheduled quality offices. It is intentionally fail-closed: a family can submit
research candidates, but only the Chief can approve a candidate for organization
publication, and publication/trading remain disabled unless separate production gates
are independently satisfied.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from enum import StrEnum
from typing import Final


class FamilyId(StrEnum):
    SCALP = "SCALP"
    SWING = "SWING"
    MULTI_DAY = "MULTI_DAY"
    FUTURE_TURNING_POINT = "FUTURE_TURNING_POINT"
    EXTERNAL_AI = "EXTERNAL_AI"


class CandidateState(StrEnum):
    RESEARCH_ONLY = "RESEARCH_ONLY"
    FAMILY_MANAGER_APPROVED = "FAMILY_MANAGER_APPROVED"
    CHIEF_APPROVED = "CHIEF_APPROVED"
    ORGANIZATION_OUTPUT = "ORGANIZATION_OUTPUT"
    REJECTED = "REJECTED"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"


@dataclass(frozen=True)
class FamilyMandate:
    family: FamilyId
    manager_role: str
    horizon: str
    analysis_roles: tuple[str, ...]
    required_risk_fields: tuple[str, ...]
    can_emit_signal: bool
    external_advice_only: bool = False


COMMON_ANALYSIS: Final[tuple[str, ...]] = (
    "price_action_and_market_structure",
    "technical_indicators_and_confluence",
    "candlestick_and_wave_formation",
    "multi_timeframe_scanner",
    "fundamental_and_macro_calendar",
    "high_impact_news_and_event_risk",
    "cross_asset_and_dxy_context",
    "market_data_quality_and_provenance",
    "entry_stop_target_risk_engine",
    "independent_counterargument_and_uncertainty",
)

FAMILY_MANDATES: Final[dict[FamilyId, FamilyMandate]] = {
    FamilyId.SCALP: FamilyMandate(
        FamilyId.SCALP, "Scalp Family Manager", "intraday / short holding",
        COMMON_ANALYSIS, ("entry", "stop_loss", "take_profit_1", "take_profit_2", "take_profit_3", "risk_reward"),
        True,
    ),
    FamilyId.SWING: FamilyMandate(
        FamilyId.SWING, "Swing Family Manager", "multi-session",
        COMMON_ANALYSIS, ("entry_zone", "stop_loss", "take_profit_1", "take_profit_2", "take_profit_3", "risk_reward"),
        True,
    ),
    FamilyId.MULTI_DAY: FamilyMandate(
        FamilyId.MULTI_DAY, "Multi-Day Family Manager", "several days",
        COMMON_ANALYSIS, ("entry_zone", "stop_loss", "take_profit_1", "take_profit_2", "take_profit_3", "risk_reward"),
        True,
    ),
    FamilyId.FUTURE_TURNING_POINT: FamilyMandate(
        FamilyId.FUTURE_TURNING_POINT, "Turning-Point Family Manager", "prospective structural reversal",
        COMMON_ANALYSIS, ("trigger_condition", "entry_zone", "invalidation_level", "stop_loss", "take_profit_1", "take_profit_2", "take_profit_3"),
        True,
    ),
    FamilyId.EXTERNAL_AI: FamilyMandate(
        FamilyId.EXTERNAL_AI, "External AI Advisory Manager", "independent advisory / any horizon",
        ("market_chart_review", "technical_and_wave_review", "fundamental_news_macro_review",
         "cross_asset_context", "risk_plan_critique", "four_horizon_candidate_review",
         "chief_and_family_manager_consultation", "dissent_and_assumption_report"),
        ("evidence_refs", "as_of_timestamp", "assumptions", "dissent", "abstain_reason"),
        False, True,
    ),
}

@dataclass(frozen=True)
class GovernancePolicy:
    chief_role: str = "Chief Decision Engineer / Organization Director"
    final_signal_approval: bool = True
    family_manager_approval_required: bool = True
    immutable_decision_log_required: bool = True
    signal_emission_enabled: bool = False
    broker_execution_enabled: bool = False
    invention_auto_promotion: bool = False
    external_ai_can_approve: bool = False
    external_ai_can_veto: bool = False
    nightly_review_local_time: time = time(22, 30)
    weekly_review_day: str = "SUNDAY"
    weekly_review_local_time: time = time(20, 0)

POLICY: Final = GovernancePolicy()


def approval_transition(state: CandidateState, *, family_manager_approved: bool,
                       chief_approved: bool, evidence_complete: bool) -> CandidateState:
    """Resolve a candidate's governance state without bypassing any approval stage."""
    if not evidence_complete:
        return CandidateState.NEEDS_MORE_EVIDENCE
    if state in (CandidateState.REJECTED, CandidateState.ORGANIZATION_OUTPUT):
        return state
    if not family_manager_approved:
        return CandidateState.RESEARCH_ONLY
    if not chief_approved:
        return CandidateState.FAMILY_MANAGER_APPROVED
    if not POLICY.final_signal_approval:
        return CandidateState.FAMILY_MANAGER_APPROVED
    return CandidateState.CHIEF_APPROVED


def invention_promotion_allowed(*, independent_evaluation_passed: bool,
                                chief_approved: bool, provenance_complete: bool,
                                out_of_sample_evidence_complete: bool) -> bool:
    """Only evaluated, evidence-backed tools may be considered for controlled adoption."""
    return all((independent_evaluation_passed, chief_approved, provenance_complete,
                out_of_sample_evidence_complete)) and not POLICY.invention_auto_promotion
