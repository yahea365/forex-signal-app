"""Five-family organizational layer for Independent Market Intelligence.

Four horizon-specific research families retain their managers and research-only
exit units. A fifth, isolated Independent AI family owns its separate candidate
and Chief shadow-review workflow; it is not a fifth trading horizon. The layer
uses append-only evidence and deliberately does not emit signals or authorize trading.
"""
from __future__ import annotations

import os

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.research.risk_exit_engine import build_risk_exit_plan
from app.research.family_contract import FAMILY_TIMEFRAMES
from app.research.organization_governance import SECURITY_OFFICE
from app.research.scanner_suite import run_specialist_scanners

ORGANIZATION_ID = "IMI-FIVE-FAMILY-ORGANIZATION-001"
ORGANIZATION_VERSION = "0.2.0"
FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")
INDEPENDENT_AI_FAMILY_ID = "INDEPENDENT_AI"
ORGANIZATIONAL_FAMILY_IDS = (*FAMILIES, INDEPENDENT_AI_FAMILY_ID)
INDEPENDENT_AI_FAMILY_ROLES = ("AI_RESEARCH_ANALYST", "AI_HYPOTHESIS_INVENTOR", "AI_ADVERSARIAL_CRITIC", "AI_PRELIMINARY_EVALUATOR", "AI_DATA_LINEAGE_AUDITOR")
INDEPENDENT_AI_SCOPES = {"AI-SCOPE-SCALP-001": "SCALP", "AI-SCOPE-SWING-001": "SWING", "AI-SCOPE-MULTI-DAY-001": "MULTI_DAY", "AI-SCOPE-TURNING-POINT-001": "FUTURE_TURNING_POINT"}

# Three distinct detection pathways already present in the codebase. They share
# the same verified snapshot and are algorithmically distinct, not statistically
# independent data sources, probability voters, or signal authorities.
DETECTION_SYSTEMS = (
    {
        "system_id": "IMI-DETECTION-TECHNICAL-SUITE-001",
        "name": "Technical and statistical diagnostic suite",
        "module": "app.research.scanner_suite.run_specialist_scanners",
        "scope": list(FAMILIES),
        "components": ["candle imaging", "wave anatomy", "spectral diagnostics", "change-point diagnostics", "GARCH volatility", "state-space/Kalman"],
        "output_role": "DESCRIPTIVE_EVIDENCE_ONLY",
    },
    {
        "system_id": "IMI-DETECTION-OPPORTUNITY-DISCOVERY-001",
        "name": "Cross-family market opportunity discovery",
        "module": "app.research.opportunity_intelligence.discover_opportunities",
        "scope": list(FAMILIES),
        "components": ["momentum alignment", "realized volatility", "trend efficiency"],
        "output_role": "HEURISTIC_RESEARCH_CANDIDATE_ONLY",
    },
    {
        "system_id": "IMI-DETECTION-TURNING-POINT-001",
        "name": "Floor and ceiling turning-point detector",
        "module": "app.research.turning_point_engine.detect_turning_point_candidates",
        "scope": ["FUTURE_TURNING_POINT"],
        "components": ["confirmed local pivots", "ATR distance", "directional reversal confirmation"],
        "output_role": "TURNING_POINT_RESEARCH_CANDIDATE_ONLY",
    },
)
DETECTION_GOVERNANCE = {
    "relationship": "PARALLEL_EVIDENCE_PATHS_NOT_MAJORITY_VOTE",
    "data_independence": "SHARED_VERIFIED_SNAPSHOT_ALGORITHMICALLY_DISTINCT_NOT_STATISTICALLY_INDEPENDENT",
    "cross_family_evidence_borrowing": "FORBIDDEN",
    "signal_emission": "DISABLED",
    "scientific_promotion": "FORBIDDEN_PENDING_ALL_FIVE_GATES_AND_INDEPENDENT_REVIEW",
}


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


# These are distinct, versioned research policies, not optimized or approved
# trading parameters. Each policy must be preregistered and evaluated OOS.
FAMILY_SPECS: dict[str, dict[str, Any]] = {
    "SCALP": {
        "manager_id": "FAMILY-MANAGER-SCALP-001",
        "manager_version": "0.1.0",
        "exit_unit_id": "SCALP-RISK-EXIT-001",
        "exit_policy_version": "SCALP-EXIT-POLICY-0.1.1",
        "primary_timeframe": FAMILY_TIMEFRAMES["SCALP"],
        "analysis_mode": "LOW_LATENCY_TIME_AWARE",
        "dispatch_profile": {
            "priority": "HIGHEST",
            "analysis_depth": "FAST_SCREEN_THEN_TARGETED_DEEPENING",
            "deadline_policy": "STRICT_FRESHNESS_AND_LATENCY_BUDGET",
            "late_result_policy": "MARK_LATE_AND_RETAIN_FOR_RESEARCH_ONLY",
            "profile_enforcement": "PRIORITY_RUNTIME_ENFORCED_ANALYSIS_DEPTH_DECLARATIVE",
        },
        "exit_policy": {"min_reward_risk": 1.5, "max_reward_risk": 3.0, "structure_lookback": 15},
        "specialists": (
            "SHORT_HORIZON_SCANNER", "MOMENTUM_ANALYST",
            "MICROSTRUCTURE_ANALYST", "SESSION_ANALYST",
            "EVENT_NEWS_INTERPRETER", "FAMILY_RISK_EXIT_ENGINE",
            "COST_AND_QUALITY_REVIEWER", "RESEARCH_NEED_DETECTOR", "FAMILY_INVENTOR",
        ),
    },
    "SWING": {
        "manager_id": "FAMILY-MANAGER-SWING-001",
        "manager_version": "0.1.0",
        "exit_unit_id": "SWING-RISK-EXIT-001",
        "exit_policy_version": "SWING-EXIT-POLICY-0.1.0",
        "primary_timeframe": FAMILY_TIMEFRAMES["SWING"],
        "analysis_mode": "BALANCED_MULTI_STAGE",
        "dispatch_profile": {
            "priority": "HIGH",
            "analysis_depth": "MULTI_STAGE_STRUCTURAL_REVIEW",
            "deadline_policy": "BOUNDED_ANALYSIS_WITH_FRESHNESS_CHECKS",
            "late_result_policy": "MARK_LATE_AND_RETAIN_FOR_RESEARCH_ONLY",
            "profile_enforcement": "PRIORITY_RUNTIME_ENFORCED_ANALYSIS_DEPTH_DECLARATIVE",
        },
        "exit_policy": {"min_reward_risk": 1.6, "max_reward_risk": 3.5, "structure_lookback": 18},
        "specialists": (
            "TREND_STRUCTURE_SCANNER", "PULLBACK_ANALYST",
            "VOLATILITY_REGIME_ANALYST", "MACRO_NEWS_INTERPRETER",
            "FAMILY_RISK_EXIT_ENGINE", "HOLDING_COST_REVIEWER",
            "OUT_OF_SAMPLE_AUDITOR", "RESEARCH_NEED_DETECTOR", "FAMILY_INVENTOR",
        ),
    },
    "MULTI_DAY": {
        "manager_id": "FAMILY-MANAGER-MULTI-DAY-001",
        "manager_version": "0.1.0",
        "exit_unit_id": "MULTI-DAY-RISK-EXIT-001",
        "exit_policy_version": "MULTI-DAY-EXIT-POLICY-0.1.0",
        "primary_timeframe": FAMILY_TIMEFRAMES["MULTI_DAY"],
        "analysis_mode": "DEEP_STRUCTURAL_AND_MACRO",
        "dispatch_profile": {
            "priority": "NORMAL",
            "analysis_depth": "DEEP_MULTI_TIMEFRAME_AND_MACRO",
            "deadline_policy": "DEEP_REVIEW_WITH_SOURCE_AS_OF_VALIDATION",
            "late_result_policy": "MARK_LATE_AND_RETAIN_FOR_RESEARCH_ONLY",
            "profile_enforcement": "PRIORITY_RUNTIME_ENFORCED_ANALYSIS_DEPTH_DECLARATIVE",
        },
        "exit_policy": {"min_reward_risk": 1.8, "max_reward_risk": 4.0, "structure_lookback": 24},
        "specialists": (
            "HIGHER_TIMEFRAME_SCANNER", "TREND_CYCLE_ANALYST",
            "RATES_AND_CROSS_ASSET_ANALYST", "MACRO_EVENT_INTERPRETER",
            "FAMILY_RISK_EXIT_ENGINE", "SWAP_GAP_WEEKEND_REVIEWER",
            "SCENARIO_AUDITOR", "RESEARCH_NEED_DETECTOR", "FAMILY_INVENTOR",
        ),
    },
    "FUTURE_TURNING_POINT": {
        "manager_id": "FAMILY-MANAGER-TURNING-POINT-001",
        "manager_version": "0.1.0",
        "exit_unit_id": "TURNING-POINT-RISK-EXIT-001",
        "exit_policy_version": "TURNING-POINT-EXIT-POLICY-0.1.0",
        "primary_timeframe": FAMILY_TIMEFRAMES["FUTURE_TURNING_POINT"],
        "analysis_mode": "DEEP_TURNING_POINT_RESEARCH",
        "dispatch_profile": {
            "priority": "NORMAL",
            "analysis_depth": "DEEP_ADVERSARIAL_STRUCTURAL_RESEARCH",
            "deadline_policy": "DEEP_REVIEW_WITH_TEMPORAL_LEAKAGE_CONTROLS",
            "late_result_policy": "MARK_LATE_AND_RETAIN_FOR_RESEARCH_ONLY",
            "profile_enforcement": "PRIORITY_RUNTIME_ENFORCED_ANALYSIS_DEPTH_DECLARATIVE",
        },
        "exit_policy": {"min_reward_risk": 2.0, "max_reward_risk": 5.0, "structure_lookback": 30},
        "specialists": (
            "TREND_EXHAUSTION_SCANNER", "STRUCTURAL_REVERSAL_ANALYST",
            "REGIME_CHANGE_ANALYST", "CYCLE_AND_MULTISCALE_ANALYST",
            "MACRO_CROSS_ASSET_INTERPRETER", "FAMILY_RISK_EXIT_ENGINE",
            "ADVERSARIAL_REVERSAL_REVIEWER", "RESEARCH_NEED_DETECTOR", "FAMILY_INVENTOR",
        ),
    },
}


CENTRAL_ROLES = (
    {"role_id": "ORG-SUPERVISOR-001", "title": "سرپرست کل سازمان", "scope": "ORGANIZATION", "authority": "COORDINATION_ONLY"},
    {"role_id": "CHIEF-DECISION-ENGINEER-001", "title": "ابرمهندس / مدیر عالی تصمیم‌گیری", "scope": "ORGANIZATION", "authority": "FINAL_SHADOW_RESEARCH_ARBITRATION"},
    {"role_id": SECURITY_OFFICE.role_id, "title": SECURITY_OFFICE.display_title, "scope": "CROSS_ORGANIZATION", "authority": "INFORMATION_PROTECTION_AND_INCIDENT_RESPONSE_ONLY", "independent": True},
    {"role_id": "SUPER-TRADER-SYNTHESIZER-001", "title": "ابر‌تریدر تصمیم‌یار و ترکیب‌کننده فرصت", "scope": "CROSS_FAMILY", "authority": "SCENARIO_SYNTHESIS_ONLY"},
    {"role_id": "DATA-STEWARD-001", "title": "مدیر کیفیت و منشأ داده", "scope": "CENTRAL", "authority": "DATA_QUALITY_ADVISORY"},
    {"role_id": "NEWS-INTELLIGENCE-001", "title": "مفسر اخبار و رویدادها", "scope": "CENTRAL", "authority": "CONTEXT_ADVISORY"},
    {"role_id": "MACRO-INTELLIGENCE-001", "title": "مفسر اقتصاد کلان و نرخ‌ها", "scope": "CENTRAL", "authority": "CONTEXT_ADVISORY"},
    {"role_id": "INDEX-CROSS-ASSET-001", "title": "مفسر شاخص‌ها و بازارهای بین‌دارایی", "scope": "CENTRAL", "authority": "CONTEXT_ADVISORY"},
    {"role_id": "QUANT-STATISTICIAN-001", "title": "آمارگر و متخصص کالیبراسیون", "scope": "CENTRAL", "authority": "SCIENTIFIC_REVIEW"},
    {"role_id": "PORTFOLIO-RISK-GOVERNANCE-001", "title": "مدیریت ریسک کل و سبد", "scope": "CENTRAL", "authority": "RISK_ADVISORY"},
    {"role_id": "ADVERSARIAL-AUDITOR-001", "title": "بازبین خصمانه و منتقد فرضیه", "scope": "CENTRAL", "authority": "INDEPENDENT_CHALLENGE"},
    {"role_id": "QUALITY-ASSURANCE-001", "title": "کنترل کیفیت و آزمون", "scope": "CENTRAL", "authority": "VALIDATION_ONLY"},
    {"role_id": "RESEARCH-INVENTION-LAB-001", "title": "آزمایشگاه ابداع و طراحی فرضیه", "scope": "SANDBOX", "authority": "HYPOTHESIS_PROPOSAL_ONLY"},
    {"role_id": "SELF-EVALUATION-LEARNING-001", "title": "خودارزیابی و یادگیری کنترل‌شده", "scope": "CENTRAL", "authority": "IMPROVEMENT_PROPOSAL_ONLY"},
    {"role_id": "KNOWLEDGE-AUDIT-OFFICE-001", "title": "دفتر دانش، شواهد و ممیزی", "scope": "CENTRAL", "authority": "APPEND_ONLY_AUDIT"},
    {"role_id": "MLOPS-RELIABILITY-001", "title": "پایداری، پایش و عملیات مدل", "scope": "CENTRAL", "authority": "RELIABILITY_ONLY"},
    {"role_id": "INVENTION-EVALUATOR-001", "title": "ارزیاب مستقل اختراعات", "scope": "CENTRAL", "authority": "PRELIMINARY_EVIDENCE_SCREEN_ONLY_FINAL_CERTIFICATION_REQUIRES_INDEPENDENT_REVIEW", "independent_from_inventor": True},
    {"role_id": "INDEPENDENT-SCIENTIFIC-REVIEWER-001", "title": "بازبین مستقل علمی نهایی", "scope": "CENTRAL", "authority": "BLIND_FINAL_CHAIN_REVIEW_ONLY", "independent_from_inventor": True},
    {"role_id": "NIGHTLY-EVALUATOR-001", "title": "ارزیاب شبانه سازمان", "scope": "CENTRAL", "authority": "NIGHTLY_AUDIT_AND_RESEARCH_HEALTH_REPORT_ONLY"},
    {"role_id": "WEEKLY-QUALITY-OFFICE-001", "title": "دفتر مستقل بهبود کیفیت هفتگی", "scope": "CENTRAL", "authority": "PROCESS_QUALITY_AND_CORRECTIVE_ACTION_TRACKING_ONLY"},
    {"role_id": "DETECTION-TECHNICAL-SUITE-001", "title": "سامانه تشخیص فنی و آماری", "scope": "ALL_FAMILIES", "authority": "DESCRIPTIVE_EVIDENCE_ONLY"},
    {"role_id": "DETECTION-OPPORTUNITY-DISCOVERY-001", "title": "سامانه کشف فرصت بازار", "scope": "ALL_FAMILIES", "authority": "HEURISTIC_RESEARCH_CANDIDATE_ONLY"},
    {"role_id": "DETECTION-TURNING-POINT-001", "title": "سامانه تشخیص کف و سقف", "scope": "FUTURE_TURNING_POINT", "authority": "TURNING_POINT_RESEARCH_CANDIDATE_ONLY"},
)


# External-model role assignments are deliberately family-scoped. A role
# appears only where its evidence is relevant; central roles remain advisory.
FAMILY_AI_ROLE_ASSIGNMENTS: dict[str, tuple[str, ...]] = {
    "SCALP": (
        "DATA_STEWARD", "TREND_STRUCTURE", "VOLATILITY", "NEWS",
        "MICROSTRUCTURE", "SESSION", "QUANT_STATISTICIAN",
        "RISK_EXECUTION", "ADVERSARIAL_AUDITOR",
    ),
    "SWING": (
        "DATA_STEWARD", "TREND_STRUCTURE", "VOLATILITY", "NEWS",
        "MACRO", "CROSS_ASSET", "QUANT_STATISTICIAN",
        "RISK_EXECUTION", "ADVERSARIAL_AUDITOR",
    ),
    "MULTI_DAY": (
        "DATA_STEWARD", "TREND_STRUCTURE", "VOLATILITY", "MACRO",
        "CROSS_ASSET", "NEWS", "QUANT_STATISTICIAN",
        "RISK_EXECUTION", "ADVERSARIAL_AUDITOR",
    ),
    "FUTURE_TURNING_POINT": (
        "DATA_STEWARD", "TREND_STRUCTURE", "VOLATILITY", "REVERSAL",
        "MACRO", "CROSS_ASSET", "QUANT_STATISTICIAN",
        "RISK_EXECUTION", "ADVERSARIAL_AUDITOR",
    ),
}


def build_family_team_manifest(family: str, configured_provider_ids: set[str] | None = None) -> dict[str, Any]:
    """Describe the independent team and honestly report provider connectivity."""
    key = str(family).strip().upper()
    if key == INDEPENDENT_AI_FAMILY_ID:
        configured_set = set(configured_provider_ids or ())
        if configured_provider_ids is None:
            provider = os.getenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "").strip().upper()
            approved = {x.strip().upper() for x in os.getenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "").split(",") if x.strip()}
            if provider and provider in approved:
                configured_set.add(provider)
        configured = sorted(configured_set)
        return {
            "organization_id": ORGANIZATION_ID, "family": INDEPENDENT_AI_FAMILY_ID,
            "family_id": "FAMILY-INDEPENDENT-AI-001",
            "family_type": "INDEPENDENT_AI_CANDIDATE_FAMILY",
            "specialist_roles": [
                {"role": role, "scope": INDEPENDENT_AI_FAMILY_ID,
                 "provider_status": "ALLOWLIST_CONFIGURED_CONNECTION_UNVERIFIED" if configured else "NOT_CONNECTED",
                 "provider_ids": configured, "authority": "ADVISORY_CANDIDATE_ONLY_NO_VOTE_NO_VETO"}
                for role in INDEPENDENT_AI_FAMILY_ROLES
            ],
            "specialist_role_count": len(INDEPENDENT_AI_FAMILY_ROLES),
            "configured_provider_id_count": len(configured),
            "verified_model_instance_count": 0,
            "model_instance_count_status": "NOT_VERIFIED",
            "external_model_cost_status": "NOT_CONFIGURED",
            "external_model_cost_usd": None,
            "scopes": [{"scope_id": scope, "horizon": horizon} for scope, horizon in INDEPENDENT_AI_SCOPES.items()],
            "evidence_isolation": "AI_FAMILY_AND_SNAPSHOT_SCOPED", "candidate_ledger": "APPEND_ONLY",
            "chief_review": "SEPARATE_AUTHENTICATED_SHADOW_REVIEW",
            "scientific_certification": "SEPARATE_INDEPENDENT_FINAL_CHAIN_REQUIRED",
            "signal_emission": "DISABLED", "broker_and_order_routing": "DISABLED",
            "production_promotion": "FORBIDDEN",
        }
    if key not in FAMILY_SPECS:
        raise ValueError("unknown research family")
    configured = set(configured_provider_ids or ())
    return {
        "organization_id": ORGANIZATION_ID,
        "family": key,
        "manager": FAMILY_SPECS[key]["manager_id"],
        "manager_authority": "FAMILY_REVIEW_AND_REPORT_ONLY",
        "detection_systems": [
            dict(item) for item in DETECTION_SYSTEMS if key in item["scope"]
        ],
        "specialist_roles": [
            {
                "role": role,
                "scope": key,
                "independent_evidence": True,
                "provider_status": "APPROVED_PROVIDER_PRESENT_ROLE_CAPABILITY_UNVERIFIED" if configured else "NO_APPROVED_PROVIDER",
                "provider_ids": sorted(configured),
                "authority": "ADVISORY_EVIDENCE_NO_VOTE_NO_VETO",
                "numeric_confidence": "REQUIRES_INDEPENDENT_CALIBRATION",
            }
            for role in FAMILY_AI_ROLE_ASSIGNMENTS[key]
        ],
        "ai_specialist_role_count": len(FAMILY_AI_ROLE_ASSIGNMENTS[key]),
        "configured_provider_id_count": len(configured),
        "verified_model_instance_count": 0,
        "model_instance_count_status": "NOT_VERIFIED",
        "external_model_cost_status": "NOT_CONFIGURED",
        "external_model_cost_usd": None,
        "central_support": [
            "NEWS", "MACRO", "CROSS_ASSET", "QUANT_STATISTICIAN",
            "RISK_EXECUTION", "ADVERSARIAL_AUDITOR",
        ],
        "evidence_isolation": "FAMILY_AND_SNAPSHOT_SCOPED",
        "cross_family_evidence_borrowing": "FORBIDDEN",
        "missing_provider_behavior": "ABSTAIN_AND_RECORD_GAP",
        "signal_emission": "DISABLED",
        "production_promotion": "FORBIDDEN",
    }


def build_organization_manifest() -> dict[str, Any]:
    configured_ai_provider = os.getenv("IMI_INDEPENDENT_AI_PROVIDER_ID", "").strip().upper()
    approved_ai_providers = {x.strip().upper() for x in os.getenv("IMI_APPROVED_INDEPENDENT_AI_PROVIDERS", "").split(",") if x.strip()}
    ai_provider_configured = bool(configured_ai_provider and configured_ai_provider in approved_ai_providers)
    ai_provider_ids = [configured_ai_provider] if ai_provider_configured else []
    families: dict[str, Any] = {}
    for family in FAMILIES:
        spec = FAMILY_SPECS[family]
        families[family] = {
            "family": family,
            "corporate_color": {"SCALP": "#00E6A0", "SWING": "#4B9DFF", "MULTI_DAY": "#B28CFF", "FUTURE_TURNING_POINT": "#F6C766"}[family],
            "workflow_authority": "SPECIALISTS_REPORT_TO_FAMILY_MANAGER; MANAGER_ESCALATES_TO_CHIEF; CHIEF_FINAL_SIGNER",
            "signal_candidate_fields": ["signal_id", "direction", "symbol", "issued_at", "entry_or_zone", "stop_loss", "take_profit_1", "take_profit_2", "take_profit_3", "snapshot_id", "session_id", "news_event_ids", "tool_ids", "evidence_refs"],
            "manager": {
                "role_id": spec["manager_id"],
                "version": spec["manager_version"],
                "authority": "FAMILY_REVIEW_AND_REPORT_ONLY",
            },
            "primary_timeframe": spec["primary_timeframe"],
            "analysis_mode": spec["analysis_mode"],
            "dispatch_profile": dict(spec["dispatch_profile"]),
            "specialists": list(spec["specialists"]),
            "ai_specialist_roles": list(FAMILY_AI_ROLE_ASSIGNMENTS[family]),
            "risk_exit_unit": {
                "unit_id": spec["exit_unit_id"],
                "policy_version": spec["exit_policy_version"],
                "policy": dict(spec["exit_policy"]),
                "validation_status": "UNVALIDATED_RESEARCH_POLICY",
                "independent_evidence_ledger": True,
                "ledger_isolation": "DEDICATED_FAMILY_DATABASE",
            },
            "evidence_scope": "FAMILY_AND_SNAPSHOT_SPECIFIC",
            "cross_family_parameter_borrowing": "FORBIDDEN",
        }
    families[INDEPENDENT_AI_FAMILY_ID] = {
        "family": INDEPENDENT_AI_FAMILY_ID, "family_id": "FAMILY-INDEPENDENT-AI-001",
        "family_type": "INDEPENDENT_AI_CANDIDATE_FAMILY",
        "manager": {"role_id": "INDEPENDENT-AI-FAMILY-LEAD-001", "authority": "INDEPENDENT_CANDIDATE_RESEARCH_ONLY"},
        "scopes": [{"scope_id": scope, "horizon": horizon} for scope, horizon in INDEPENDENT_AI_SCOPES.items()],
        "specialists": list(INDEPENDENT_AI_FAMILY_ROLES),
        "specialist_role_count": len(INDEPENDENT_AI_FAMILY_ROLES),
        "configured_provider_ids": ai_provider_ids,
        "configured_provider_id_count": len(ai_provider_ids),
        "verified_model_instance_count": 0,
        "model_instance_count_status": "CONFIGURED_NOT_RUNTIME_VERIFIED" if ai_provider_configured else "NOT_VERIFIED",
        "external_model_cost_status": "NOT_APPLICABLE_LOCAL_PROVIDER" if configured_ai_provider == "OLLAMA" else "NOT_CONFIGURED",
        "external_model_cost_usd": None,
        "provider_compute_cost_status": "LOCAL_RESOURCE_COST_UNMONETIZED" if configured_ai_provider == "OLLAMA" else "EXTERNAL_PROVIDER_COST_NOT_CONFIGURED",
        "provider_status": "ALLOWLIST_CONFIGURED_CONNECTION_UNVERIFIED" if ai_provider_configured else "NOT_CONNECTED_UNLESS_OPERATOR_ALLOWLIST_AND_SMOKE_TEST",
        "candidate_ledger": "APPEND_ONLY",
        "chief_review": "SEPARATE_AUTHENTICATED_SHADOW_REVIEW",
        "scientific_certification": "SEPARATE_INDEPENDENT_FINAL_CHAIN_REQUIRED",
        "risk_exit_unit": None, "evidence_scope": "AI_FAMILY_AND_SNAPSHOT_SPECIFIC",
        "cross_family_evidence_borrowing": "FORBIDDEN",
        "provider_status": "NOT_CONNECTED_UNLESS_OPERATOR_ALLOWLIST_AND_SMOKE_TEST",
        "signal_emission": "DISABLED", "trading": "DISABLED",
    }
    return {
        "organization_id": ORGANIZATION_ID,
        "organization_version": ORGANIZATION_VERSION,
        "organizational_family_count": len(ORGANIZATIONAL_FAMILY_IDS),
        "core_trading_horizon_families": list(FAMILIES),
        "independent_ai_candidate_family": INDEPENDENT_AI_FAMILY_ID,
        "status": "RESEARCH_DESIGN_AND_SHADOW_ONLY",
        "families": families,
        "detection_systems": [dict(item) for item in DETECTION_SYSTEMS],
        "detection_governance": dict(DETECTION_GOVERNANCE),
        "invention_governance": {
            "family_need_detector_role": "RESEARCH_NEED_DETECTOR",
            "family_inventor_role": "FAMILY_INVENTOR",
            "central_evaluator_role": "INVENTION-EVALUATOR-001",
            "central_evaluator_scope": "PRELIMINARY_EVIDENCE_INTAKE_SCREEN_ONLY",
            "independent_certifier_role": "INDEPENDENT-SCIENTIFIC-REVIEWER-001",
            "independent_certification": "FINAL_CHAIN_AND_INDEPENDENT_REVIEW_REQUIRED",
            "inventor_may_evaluate_own_invention": False,
            "automatic_promotion": "FORBIDDEN",
        },
        "operating_cadence": {
            "nightly_audit": {
                "default_local_time": "22:30",
                "timezone_environment_variable": "IMI_TIMEZONE",
                "default_timezone": "Europe/Berlin",
                "includes_organization_wide_self_audit": True,
                "max_instances": 1,
            },
            "weekly_quality_office": {
                "day_of_week": "SUNDAY",
                "default_local_time": "20:00",
                "timezone_environment_variable": "IMI_TIMEZONE",
                "default_timezone": "Europe/Berlin",
                "append_only_report": True,
                "max_instances": 1,
            },
        },
        "central_roles": [dict(role) for role in CENTRAL_ROLES],
        "control_units": {
            "SECURITY_OFFICE": {
                "role_id": SECURITY_OFFICE.role_id,
                "display_title": SECURITY_OFFICE.display_title,
                "reports_to": SECURITY_OFFICE.reports_to,
                "independent_of_signal_families": SECURITY_OFFICE.independent_of_signal_families,
                "responsibilities": list(SECURITY_OFFICE.responsibilities),
                "authorities": list(SECURITY_OFFICE.authorities),
                "prohibited_authorities": list(SECURITY_OFFICE.prohibited_authorities),
                "secret_handling": "METADATA_ONLY_UNLESS_CHIEF_AUTHORIZES_A_SCOPED_INCIDENT_RESPONSE",
                "ai_data_policy": "SANITIZED_MINIMUM_NECESSARY_CONTEXT_ONLY",
            }
        },
        "governance": {
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "family_manager_authority": "REVIEW_AND_REPORT_ONLY",
            "super_trader_authority": "SCENARIO_SYNTHESIS_ONLY",
            "signal_emission": "DISABLED",
            "external_ai_signal_submission": "FORBIDDEN_ADVISORY_ONLY",
            "broker_and_order_routing": "DISABLED",
            "security_office_authority": "INFORMATION_PROTECTION_AND_INCIDENT_RESPONSE_ONLY",
            "automatic_parameter_promotion": "FORBIDDEN",
            "human_approval_required_for_promotion": True,
            "family_evidence_must_remain_separate": True,
            "scientific_acceptance_gates_are_not_bypassable": True,
        },
        "operating_model": {
            "chief_executive": {
                "role_id": "CHIEF-DECISION-ENGINEER-001",
                "display_title": "رئیس کل سازمان IMI",
                "final_authority": ["ORGANIZATION_SIGNAL_RESEARCH_APPROVAL", "NEW_TOOL_MODEL_PROMOTION", "CORRECTIVE_ACTION_DIRECTIVE"],
                "signature_required_for_official_output": True,
                "can_bypass_evidence_and_scientific_gates": False,
            },
            "family_workflow": [
                "SPECIALISTS_SCAN_AND_ANALYZE_SHARED_VERIFIED_MARKET_SNAPSHOT",
                "SPECIALISTS_SUBMIT_EVIDENCE_AND_COUNTER_EVIDENCE_TO_FAMILY_MANAGER",
                "FAMILY_MANAGER_REVIEWS_RISK_EXIT_COST_NEWS_MACRO_AND_CONTEXT",
                "FAMILY_MANAGER_ESCALATES_SIGNED_RESEARCH_PACKET_TO_CHIEF",
                "CHIEF_APPROVES_REJECTS_OR_REQUESTS_MORE_EVIDENCE",
                "ONLY_CHIEF_APPROVED_PACKET_MAY_ENTER_ORGANIZATION_APPROVED_OUTPUT_LEDGER",
            ],
            "ai_workflow": [
                "EXTERNAL_AI_PROVIDER_MUST_BE_OPERATOR_CONFIGURED_ALLOWLISTED_AND_SMOKE_TESTED",
                "AI_GENERATES_FOUR_HORIZON_CANDIDATE_TYPES_WITH_AI_ORIGIN_LABEL",
                "AI_CANDIDATES_ROUTE_DIRECTLY_TO_CHIEF_WITH_MODEL_PROMPT_DATA_AND_COST_LINEAGE",
                "AI_ADVISES_ALL_FAMILY_MANAGERS_NEED_DETECTOR_INVENTOR_AND_EVALUATOR",
                "AI_PROVIDER_UNAVAILABLE_OR_UNVERIFIED_MEANS_NO_CONNECTED_STATUS_AND_NO_AI_CANDIDATE",
            ],
            "market_scan_domains": [
                "MULTI_TIMEFRAME_CANDLES_AND_PRICE_STRUCTURE",
                "WAVE_PATTERN_AND_CYCLE_DIAGNOSTICS",
                "LIQUIDITY_SWEEP_AND_FALSE_BREAKOUT_HEURISTICS",
                "VOLATILITY_REGIME_AND_CHANGE_POINT",
                "SESSION_AND_SYMBOL_SPECIFIC_BEHAVIOR",
                "NEWS_EVENT_ID_SOURCE_AND_RECEIVED_AT",
                "MACRO_RATES_CENTRAL_BANKS_INFLATION_EMPLOYMENT",
                "DXY_AND_CROSS_ASSET_CONTEXT",
                "SPREAD_COMMISSION_SLIPPAGE_AND_SWAP_COSTS",
            ],
            "market_maker_behavior_limit": "PUBLIC_PRICE_AND_AVAILABLE_VOLUME_DATA_ONLY; HIDDEN_DEALER_BOOK_OR_INTENT_IS_NOT_CLAIMED",
            "scanner_operation": {
                "scanner_suite_id": "IMI-SPECIALIST-SCANNER-SUITE-001",
                "scan_each_verified_snapshot": True,
                "parallel_evidence_paths": True,
                "scanner_failure_isolated": True,
                "missing_or_stale_evidence_action": "ABSTAIN_AND_LOG_GAP",
                "scanner_vote_or_signature_authority": "NONE",
                "current_scanner_count": 6,
                "current_scanners": ["CANDLE_IMAGING", "WAVE_ANATOMY", "SPECTRAL_DIAGNOSTICS", "CHANGE_POINT", "GARCH_VOLATILITY", "STATE_SPACE_KALMAN"],
            },
            "tool_contextual_scheduling": {
                "tool_identity_and_version_required": True,
                "scope_dimensions": ["SYMBOL", "FAMILY", "HORIZON", "SESSION_ID", "REGIME", "NEWS_EVENT_ID", "EVENT_CONTEXT"],
                "selection_uses_verified_evidence_profiles": True,
                "context_mismatch_forbids_performance_borrowing": True,
                "family_manager_owns_schedule_and_scope": True,
                "automatic_tool_promotion": "FORBIDDEN",
            },
            "signal_card_contract": {
                "direction": ["BUY", "SELL"],
                "required_fields": ["signal_id", "origin_family_or_AI", "issued_at", "symbol", "timeframe", "entry_or_entry_zone", "stop_loss", "take_profit_1", "take_profit_2", "take_profit_3", "snapshot_id", "news_event_ids", "evidence_refs", "chief_decision_id"],
                "official_output_requires_chief_approval": True,
                "unverified_confidence_or_win_rate": "FORBIDDEN",
            },
            "evaluation_offices": {
                "nightly_audit_local_time": "22:30",
                "nightly_audit_timezone": "Europe/Berlin",
                "nightly_report_to_chief": True,
                "weekly_quality_office": "SUNDAY_20:00_EUROPE_BERLIN",
                "weekly_report_to_chief": True,
                "corrective_decision_ledger": "APPEND_ONLY",
                "metrics_must_disclose_sample_size_costs_and_OOS_status": True,
            },
            "organization_output_policy": "SHADOW_RESEARCH_AND_CHIEF_APPROVED_RESEARCH_LEDGER_ONLY",
            "broker_execution": "DISABLED",
        },
        "implementation_status": {
            "role_manifest": "IMPLEMENTED",
            "family_exit_adapters": "IMPLEMENTED_RESEARCH_ONLY",
            "family_manager_reporting": "IMPLEMENTED_SHADOW_ONLY",
            "family_exit_ledgers": "DEDICATED_APPEND_ONLY_PER_FAMILY_DATABASE",
            "super_trader_synthesizer": "IMPLEMENTED_NON_VOTING_SCENARIO_MAP",
            "external_specialist_models": "NOT_CONNECTED",
            "local_qwen": "CONFIGURED_NOT_RUNTIME_VERIFIED" if configured_ai_provider == "OLLAMA" and ai_provider_configured else "SUPPORTED_LOOPBACK_PROVIDER_AWAITING_APPROVED_DEPLOYMENT",
            "external_model_cost_tracking": "NOT_CONFIGURED",
            "live_market_provider": "CONFIGURATION_DEPENDENT",
            "automated_trading": "DISABLED",
        },
    }


class FamilyRiskExitUnit:
    """Family-locked adapter around the existing shared geometry library."""

    def __init__(self, family: str):
        if family not in FAMILY_SPECS:
            raise ValueError("unsupported family")
        self.family = family
        self.spec = FAMILY_SPECS[family]

    def plan(self, *, family: str, direction: str, entry_price: float | None,
             candles: list[dict[str, Any]]) -> dict[str, Any]:
        if family != self.family:
            raise ValueError("family risk/exit unit cannot process another family's request")
        policy = self.spec["exit_policy"]
        if entry_price is None:
            result = {
                "engine_id": self.spec["exit_unit_id"],
                "status": "UNAVAILABLE",
                "reason": "MISSING_REFERENCE_PRICE",
                "family": self.family,
                "stop_loss": None,
                "take_profit": None,
                "position_sizing": "DISABLED",
            }
        else:
            result = build_risk_exit_plan(
                family=self.family,
                direction=direction,
                entry_price=entry_price,
                candles=candles,
                min_reward_risk=policy["min_reward_risk"],
                max_reward_risk=policy["max_reward_risk"],
                structure_lookback=policy["structure_lookback"],
            )
        return {
            **result,
            "engine_id": self.spec["exit_unit_id"],
            "family": self.family,
            "unit_policy_version": self.spec["exit_policy_version"],
            "unit_policy": dict(policy),
            "policy_validation": "UNVALIDATED_RESEARCH_POLICY",
            "evidence_ledger_scope": self.family,
            "cross_family_borrowing": "FORBIDDEN",
            "signal_emission": "DISABLED",
            "order_routing": "DISABLED",
        }


FAMILY_EXIT_UNITS = {family: FamilyRiskExitUnit(family) for family in FAMILIES}


def _snapshot_manifest(snapshot: Any) -> dict[str, Any]:
    meta = {
        "snapshot_id": getattr(snapshot, "snapshot_id", None),
        "symbol": getattr(snapshot, "symbol", None),
        "timeframe": getattr(snapshot, "timeframe", None),
        "source": getattr(snapshot, "source", None),
        "source_timestamp": getattr(snapshot, "source_timestamp", None),
    }
    candles = getattr(snapshot, "candles", None)
    if isinstance(candles, (list, tuple)) and candles:
        digest_payload = {**meta, "candles": list(candles)}
        scope = "FULL_OHLC_SNAPSHOT"
    else:
        digest_payload = meta
        scope = "METADATA_ONLY_INCOMPLETE"
    return {**meta, "snapshot_sha256": canonical_sha256(digest_payload), "hash_scope": scope}


def _scanner_manifest(scanner_suite: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(scanner_suite, dict):
        return {"suite_id": None, "suite_status": "NOT_PROVIDED", "scanners": []}
    try:
        scanner_digest = canonical_sha256(scanner_suite)
        digest_status = "VERIFIED"
    except (TypeError, ValueError):
        scanner_digest = None
        digest_status = "UNHASHABLE_SCANNER_PAYLOAD"
    scanners = []
    for item in scanner_suite.get("scanners", []):
        if not isinstance(item, dict):
            continue
        scanners.append({
            "scanner_id": str(item.get("scanner_id", "UNKNOWN"))[:100],
            "status": str(item.get("status", "UNKNOWN"))[:64],
            "reason": str(item.get("reason", ""))[:400],
        })
    return {
        "suite_id": scanner_suite.get("suite_id"),
        "suite_status": scanner_suite.get("suite_status", "UNKNOWN"),
        "scanner_count": scanner_suite.get("scanner_count", len(scanners)),
        "completed_scanners": scanner_suite.get("completed_scanners"),
        "unavailable_scanners": scanner_suite.get("unavailable_scanners"),
        "scanner_payload_sha256": scanner_digest,
        "scanner_payload_integrity": digest_status,
        "scanners": scanners,
    }


def _dissent_manifest(specialists: Any) -> list[dict[str, Any]]:
    if not isinstance(specialists, list):
        return []
    dissent = []
    for item in specialists:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status", item.get("verdict", ""))).upper()
        findings = item.get("findings", [])
        explicit_dissent = item.get("dissent", [])
        if status in {"CONTRADICT", "BLOCK", "ABSTAIN", "FAIL", "CONTEXT_MISSING"} or explicit_dissent:
            dissent.append({
                "specialist": str(item.get("specialist", item.get("role", "UNKNOWN")))[:100],
                "status": status or "UNSPECIFIED",
                "findings": [str(x)[:400] for x in findings[:10]] if isinstance(findings, list) else [],
                "dissent": [str(x)[:400] for x in explicit_dissent[:10]] if isinstance(explicit_dissent, list) else [],
            })
    return dissent


class FamilyManager:
    """Deterministic family manager: review, preserve dissent, and report to chief."""

    def __init__(self, family: str, report_registry: "OrganizationReportRegistry | None" = None,
                 exit_registry: "FamilyExitPlanRegistry | None" = None):
        if family not in FAMILY_SPECS:
            raise ValueError("unsupported family")
        self.family = family
        self.spec = FAMILY_SPECS[family]
        self.exit_unit = FAMILY_EXIT_UNITS[family]
        self.report_registry = report_registry
        self.exit_registry = exit_registry

    def scan(self, snapshot: Any) -> dict[str, Any] | None:
        """Dispatch this family's snapshot; missing scan inputs fail closed."""
        try:
            result = run_specialist_scanners(snapshot, family=self.family)
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            return None
        result["dispatching_family_manager"] = self.spec["manager_id"]
        result["dispatch_scope"] = self.family
        result["signal_voting"] = "FORBIDDEN"
        result["signal_emission"] = "DISABLED"
        return result

    def review(self, snapshot: Any, lane: dict[str, Any],
               scanner_suite: dict[str, Any] | None = None,
               persist: bool = True) -> dict[str, Any]:
        if not isinstance(lane, dict):
            raise ValueError("family decision lane must be an object")
        lane_family = lane.get("family", self.family)
        if lane_family != self.family:
            raise ValueError("family manager cannot review another family's lane")
        snapshot_meta = _snapshot_manifest(snapshot)
        candles = getattr(snapshot, "candles", [])
        if not isinstance(candles, (list, tuple)):
            candles = []
        candidate_direction = str(lane.get("candidate_direction", "WAIT")).upper()
        reference_price = lane.get("reference_price")
        risk_plan = self.exit_unit.plan(
            family=self.family, direction=candidate_direction,
            entry_price=reference_price, candles=list(candles),
        )
        if self.exit_registry is not None:
            exit_record = self.exit_registry.append(risk_plan, snapshot_meta)
            stable_exit_record = {
                key: value for key, value in exit_record.items()
                if key != "idempotent_replay"
            }
            risk_plan = {**risk_plan, **stable_exit_record}
        scanner_meta = _scanner_manifest(scanner_suite)
        if isinstance(scanner_suite, dict):
            scanner_meta["deadline_status"] = scanner_suite.get("deadline_status", "UNBOUNDED")
            scanner_meta["dispatch_priority"] = scanner_suite.get("dispatch_priority")
            scanner_meta["deadline_budget_seconds"] = scanner_suite.get("deadline_budget_seconds")
            scanner_meta["elapsed_seconds_before_manager_review"] = scanner_suite.get(
                "elapsed_seconds_before_manager_review"
            )
        dissent = _dissent_manifest(lane.get("specialists", []))
        data_complete = snapshot_meta["hash_scope"] == "FULL_OHLC_SNAPSHOT"
        scanner_complete = (
            scanner_meta["suite_status"] == "COMPLETED"
            and scanner_meta.get("scanner_payload_integrity") == "VERIFIED"
        )
        risk_available = risk_plan.get("status") == "RESEARCH_PLAN_AVAILABLE"
        if not data_complete:
            manager_status = "PARTIAL_INPUT"
            recommendation = "ABSTAIN_INCOMPLETE_SNAPSHOT"
        elif candidate_direction not in {"BUY", "SELL"}:
            manager_status = "NO_SETUP"
            recommendation = "WAIT_FOR_VALID_CANDIDATE"
        elif scanner_meta["suite_status"] == "NOT_PROVIDED":
            manager_status = "PARTIAL_INPUT"
            recommendation = "ABSTAIN_NO_SCANNER_SUITE"
        elif scanner_meta.get("deadline_status") == "LATE":
            manager_status = "LATE_RESEARCH_ONLY"
            recommendation = "RETAIN_LATE_RESULT_FOR_RESEARCH_ONLY"
        elif not scanner_complete:
            manager_status = "REVIEW_COMPLETE_WITH_SCANNER_GAPS"
            recommendation = "FOR_CHIEF_REVIEW_WITH_SCANNER_GAPS"
        elif not risk_available:
            manager_status = "RISK_GEOMETRY_UNAVAILABLE"
            recommendation = "RETAIN_CANDIDATE_BUT_ESCALATE_RISK_GAP"
        else:
            manager_status = "REVIEW_COMPLETE"
            recommendation = "FOR_CHIEF_REVIEW_ONLY"
        report = {
            "organization_id": ORGANIZATION_ID,
            "family": self.family,
            "manager_id": self.spec["manager_id"],
            "manager_version": self.spec["manager_version"],
            "snapshot": snapshot_meta,
            "market_context": {
                key: str(value).strip().upper()[:64]
                for key, value in (lane.get("market_context") or {}).items()
                if key in {"session", "session_id", "regime", "regime_id", "event_context", "event_type", "event_id", "event_currency", "event_impact"}
                and isinstance(value, str) and value.strip()
            } if isinstance(lane.get("market_context"), dict) else {
                "session": str(lane.get("session", "UNKNOWN")).strip().upper()[:64],
                "regime": str(lane.get("regime", "UNKNOWN")).strip().upper()[:64],
                "event_context": str(lane.get("event_context", "UNKNOWN")).strip().upper()[:64],
                "event_type": str(lane.get("event_type", "UNKNOWN")).strip().upper()[:64],
            },
            "tool_ids": [
                item["scanner_id"] for item in scanner_suite.get("scanners", [])
                if isinstance(item, dict) and isinstance(item.get("scanner_id"), str)
            ] if isinstance(scanner_suite, dict) else [],
            "tool_usage_context": [
                {
                    "tool_id": item.get("scanner_id"),
                    "tool_version": item.get("version", "UNKNOWN"),
                    "status": item.get("status", "UNKNOWN"),
                    "symbol": snapshot_meta.get("symbol"),
                    "timeframe": snapshot_meta.get("timeframe"),
                    "source_timestamp": snapshot_meta.get("source_timestamp"),
                    "session": (lane.get("market_context") or {}).get("session", (lane.get("market_context") or {}).get("session_id", lane.get("session", "UNKNOWN"))) if isinstance(lane.get("market_context", {}), dict) else "UNKNOWN",
                    "regime": (lane.get("market_context") or {}).get("regime", (lane.get("market_context") or {}).get("regime_id", lane.get("regime", "UNKNOWN"))) if isinstance(lane.get("market_context", {}), dict) else "UNKNOWN",
                    "event_context": (lane.get("market_context") or {}).get("event_context", lane.get("event_context", "UNKNOWN")) if isinstance(lane.get("market_context", {}), dict) else "UNKNOWN",
                    "event_id": (lane.get("market_context") or {}).get("event_id", "UNKNOWN") if isinstance(lane.get("market_context", {}), dict) else "UNKNOWN",
                }
                for item in scanner_suite.get("scanners", [])
                if isinstance(item, dict)
            ] if isinstance(scanner_suite, dict) else [],
            "research_needs": [item for item in lane.get("research_needs", [])[:20] if isinstance(item, dict)] if isinstance(lane.get("research_needs"), list) else [],
            "tool_recommendations": [item for item in lane.get("tool_recommendations", [])[:20] if isinstance(item, dict)] if isinstance(lane.get("tool_recommendations"), list) else [],
            "invention_feedback": [item for item in lane.get("invention_feedback", [])[:20] if isinstance(item, dict)] if isinstance(lane.get("invention_feedback"), list) else [],
            "manager_escalation_packet": {
                "packet_id": "IMI-MGR-" + canonical_sha256({"family": self.family, "snapshot": snapshot_meta, "candidate": candidate_direction})[:16].upper(),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "opportunity_packet_included": True,
                "tool_recommendation_count": len(lane.get("tool_recommendations", [])) if isinstance(lane.get("tool_recommendations"), list) else 0,
                "invention_feedback_count": len(lane.get("invention_feedback", [])) if isinstance(lane.get("invention_feedback"), list) else 0,
                "research_need_count": len(lane.get("research_needs", [])) if isinstance(lane.get("research_needs"), list) else 0,
                "delivery_status": "RECORDED_FOR_CHIEF_REVIEW",
                "execution": "RESEARCH_ONLY_NO_ORDER_NO_EXECUTION",
            },
            "candidate": {
                "direction": candidate_direction,
                "chief_preliminary_direction": str(lane.get("final_direction", "WAIT")).upper(),
                "reference_price": reference_price,
                "horizon": lane.get("horizon"),
                "candidate_status": lane.get("opportunity_status", lane.get("decision", "UNKNOWN")),
                "rationale": str(lane.get("rationale", ""))[:2000],
            },
            "manager_status": manager_status,
            "manager_recommendation": recommendation,
            "scanner_review": scanner_meta,
            "specialist_dissent": dissent,
            "risk_exit_review": risk_plan,
            "legacy_risk_exit_baseline": lane.get("risk_exit_plan"),
            "gate_result": lane.get("gate_result"),
            "failed_critical_specialists": lane.get("failed_critical_specialists", []),
            "findings": [
                "Family review is advisory and does not issue or approve a trade signal.",
                "The family-specific risk/exit adapter owns its policy and evidence scope.",
                "Unvalidated policy values are research hypotheses, not calibrated trading settings.",
            ],
            "report_to_chief": True,
            "manager_authority": "FAMILY_REVIEW_AND_REPORT_ONLY",
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }
        if persist and self.report_registry is not None:
            stored = self.report_registry.append(report)
            return {**report, **stored}
        return report


class FamilyExitPlanRegistry:
    """Append-only plan ledger stored in a dedicated database for one family."""

    def __init__(self, path: str, family: str):
        if family not in FAMILY_SPECS:
            raise ValueError("unsupported family")
        self.path = str(path)
        self.family = family
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS family_exit_plans (
                    plan_id TEXT PRIMARY KEY,
                    family TEXT NOT NULL,
                    snapshot_id TEXT,
                    plan_sha256 TEXT NOT NULL UNIQUE,
                    plan_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE TRIGGER IF NOT EXISTS family_exit_plans_no_update
                BEFORE UPDATE ON family_exit_plans
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS family_exit_plans_no_delete
                BEFORE DELETE ON family_exit_plans
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")

    def append(self, plan: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(plan, dict) or plan.get("family") != self.family:
            raise ValueError("exit plan does not belong to this family ledger")
        expected_engine = FAMILY_SPECS[self.family]["exit_unit_id"]
        if plan.get("engine_id") != expected_engine:
            raise ValueError("exit plan engine identity does not match family ledger")
        if plan.get("unit_policy_version") != FAMILY_SPECS[self.family]["exit_policy_version"]:
            raise ValueError("exit plan policy version does not match family ledger")
        if plan.get("policy_validation") != "UNVALIDATED_RESEARCH_POLICY":
            raise ValueError("exit plan must retain its unvalidated research-only status")
        if plan.get("signal_emission") != "DISABLED" or plan.get("order_routing") != "DISABLED":
            raise ValueError("family exit plan ledger accepts research-only plans")
        clean_plan = {
            key: value for key, value in plan.items()
            if key not in {"plan_id", "plan_sha256", "recorded_at", "idempotent_replay"}
        }
        payload = {
            "family": self.family,
            "snapshot": {
                "snapshot_id": snapshot.get("snapshot_id"),
                "snapshot_sha256": snapshot.get("snapshot_sha256"),
                "symbol": snapshot.get("symbol"),
                "timeframe": snapshot.get("timeframe"),
                "source_timestamp": snapshot.get("source_timestamp"),
            },
            "plan": clean_plan,
            "ledger_scope": self.family,
        }
        digest = canonical_sha256(payload)
        plan_id = "FEP-" + self.family + "-" + digest[:16].upper()
        stored = {**payload, "plan_id": plan_id, "plan_sha256": digest}
        encoded = json.dumps(stored, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT plan_id, created_at FROM family_exit_plans WHERE plan_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                return {"plan_id": existing[0], "plan_sha256": digest,
                        "recorded_at": existing[1], "idempotent_replay": True}
            db.execute(
                "INSERT INTO family_exit_plans VALUES(?,?,?,?,?,?)",
                (plan_id, self.family, snapshot.get("snapshot_id"), digest, encoded, now),
            )
        return {"plan_id": plan_id, "plan_sha256": digest,
                "recorded_at": now, "idempotent_replay": False}

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        limit = min(limit, 2000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT plan_json, plan_sha256 FROM family_exit_plans ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for encoded, digest in rows:
            item = json.loads(encoded)
            content = {key: value for key, value in item.items() if key not in {"plan_id", "plan_sha256"}}
            if canonical_sha256(content) != digest or item.get("plan_sha256") != digest:
                raise RuntimeError("family exit-plan ledger integrity check failed")
            result.append(item)
        return result


class OrganizationReportRegistry:
    """Append-only SQLite ledger for family-manager reports."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS family_manager_reports (
                    report_id TEXT PRIMARY KEY,
                    family TEXT NOT NULL,
                    snapshot_id TEXT,
                    report_sha256 TEXT NOT NULL UNIQUE,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_family_reports ON family_manager_reports(family, created_at DESC)")
            db.execute("""CREATE TRIGGER IF NOT EXISTS family_reports_no_update
                BEFORE UPDATE ON family_manager_reports
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS family_reports_no_delete
                BEFORE DELETE ON family_manager_reports
                BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")

    def append(self, report: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(report, dict) or report.get("family") not in FAMILIES:
            raise ValueError("valid family-manager report is required")
        expected_manager = FAMILY_SPECS[report["family"]]["manager_id"]
        if report.get("manager_id") != expected_manager:
            raise ValueError("manager identity does not match the reported family")
        if report.get("decision_authority") != "CHIEF_DECISION_ENGINEER_ONLY":
            raise ValueError("family manager cannot claim final decision authority")
        if report.get("signal_emission") != "DISABLED" or report.get("trading") != "DISABLED":
            raise ValueError("manager reports must remain non-executable")
        if "report_id" in report or "report_sha256" in report:
            raise ValueError("report_id and report_sha256 are registry-managed fields")
        digest = canonical_sha256(report)
        report_id = "FMR-" + digest[:20].upper()
        stored_report = {**report, "report_id": report_id, "report_sha256": digest}
        encoded = json.dumps(stored_report, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        now = datetime.now(timezone.utc).isoformat()
        snapshot_id = report.get("snapshot", {}).get("snapshot_id")
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT report_id, created_at FROM family_manager_reports WHERE report_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                return {"report_id": existing[0], "recorded_at": existing[1], "idempotent_replay": True}
            db.execute(
                "INSERT INTO family_manager_reports VALUES(?,?,?,?,?,?)",
                (report_id, report["family"], snapshot_id, digest, encoded, now),
            )
        return {"report_id": report_id, "report_sha256": digest,
                "recorded_at": now, "idempotent_replay": False}

    def list(self, family: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if family is not None and family not in FAMILIES:
            raise ValueError("unsupported family")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        limit = min(limit, 2000)
        query = "SELECT report_json, report_sha256, created_at FROM family_manager_reports"
        params: tuple[Any, ...] = ()
        if family:
            query += " WHERE family=?"
            params = (family,)
        query += " ORDER BY created_at DESC LIMIT ?"
        with sqlite3.connect(self.path) as db:
            rows = db.execute(query, (*params, limit)).fetchall()
        result = []
        for encoded, digest, created_at in rows:
            item = json.loads(encoded)
            content = {key: value for key, value in item.items() if key not in {"report_id", "report_sha256"}}
            if canonical_sha256(content) != digest or item.get("report_sha256") != digest:
                raise RuntimeError("family-manager report integrity check failed")
            result.append({**item, "recorded_at": created_at})
        return result

    def get(self, report_id: str) -> dict[str, Any] | None:
        if not isinstance(report_id, str) or not report_id.strip():
            raise ValueError("report_id is required")
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT report_json, report_sha256 FROM family_manager_reports WHERE report_id=?",
                (report_id.strip(),),
            ).fetchone()
        if not row:
            return None
        item = json.loads(row[0])
        content = {key: value for key, value in item.items() if key not in {"report_id", "report_sha256"}}
        if canonical_sha256(content) != row[1] or item.get("report_sha256") != row[1]:
            raise RuntimeError("family-manager report integrity check failed")
        return item


def arbitrate_family_reports(
    reports: list[dict[str, Any]],
    super_trader_synthesis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Chief-level family-by-family arbitration; never a cross-family vote."""
    if not isinstance(reports, list):
        raise ValueError("family manager reports must be a list")
    by_family: dict[str, dict[str, Any]] = {}
    for report in reports:
        if not isinstance(report, dict) or report.get("family") not in FAMILIES:
            raise ValueError("chief arbitration requires valid family-manager reports")
        if report["family"] in by_family:
            raise ValueError("chief arbitration received duplicate family reports")
        if report.get("manager_id") != FAMILY_SPECS[report["family"]]["manager_id"]:
            raise ValueError("chief arbitration received a mismatched family-manager identity")
        if report.get("manager_authority") != "FAMILY_REVIEW_AND_REPORT_ONLY":
            raise ValueError("chief arbitration requires a valid family-manager authority contract")
        if report.get("signal_emission") != "DISABLED" or report.get("trading") != "DISABLED":
            raise ValueError("chief arbitration accepts research-only manager reports")
        by_family[report["family"]] = report

    decisions = []
    for family in FAMILIES:
        report = by_family.get(family)
        if report is None:
            decisions.append({
                "family": family, "shadow_direction": "WAIT",
                "status": "NO_MANAGER_REPORT",
                "reasons": ["No validated family-manager report was received."],
            })
            continue
        candidate = report.get("candidate", {})
        direction = str(candidate.get("direction", "WAIT")).upper()
        preliminary = str(candidate.get("chief_preliminary_direction", "WAIT")).upper()
        gate = report.get("gate_result") or {}
        exit_plan = report.get("risk_exit_review") or {}
        reasons = []
        warnings = []
        if direction not in {"BUY", "SELL"}:
            reasons.append("No directional candidate.")
        manager_status = report.get("manager_status")
        if manager_status not in {"REVIEW_COMPLETE", "REVIEW_COMPLETE_WITH_SCANNER_GAPS"}:
            reasons.append("Family manager did not complete a review with sufficient inputs.")
        if manager_status == "REVIEW_COMPLETE_WITH_SCANNER_GAPS":
            warnings.append("Some specialist scanners were unavailable; the gap is retained for chief review.")
        if gate.get("approved") is not True:
            reasons.append("Scientific or critical evidence gates are not all approved.")
        if preliminary != direction:
            reasons.append("Preliminary chief direction does not match the family candidate.")
        if exit_plan.get("status") != "RESEARCH_PLAN_AVAILABLE":
            reasons.append("Family-specific risk/exit geometry is unavailable.")
        if exit_plan.get("policy_validation") != "SCIENTIFICALLY_APPROVED":
            reasons.append("Family-specific exit policy has not passed independent scientific approval.")
        accepted = not reasons
        decisions.append({
            "family": family,
            "shadow_direction": direction if accepted else "WAIT",
            "status": (
                "SHADOW_RESEARCH_ACCEPTED_WITH_GAPS"
                if accepted and warnings else
                "SHADOW_RESEARCH_ACCEPTED" if accepted else "WAIT"
            ),
            "manager_report_id": report.get("report_id"),
            "reasons": reasons,
            "warnings": warnings,
            "risk_exit_plan_id": exit_plan.get("plan_id"),
        })

    return {
        "chief_role": "CHIEF-DECISION-ENGINEER-001",
        "status": "SHADOW_RESEARCH_ARBITRATION",
        "family_decisions": decisions,
        "super_trader_alignment_context": (
            super_trader_synthesis.get("alignment_state")
            if isinstance(super_trader_synthesis, dict) else "NOT_PROVIDED"
        ),
        "decision_rule": (
            "Each family is assessed independently against its own manager report, "
            "scientific gates and family-specific risk geometry. No majority vote, "
            "cross-family veto or evidence borrowing is permitted."
        ),
        "signal_emission": "DISABLED",
        "broker_and_order_routing": "DISABLED",
        "trading": "DISABLED",
    }


class OpportunitySynthesizer:
    """Cross-family scenario mapper; it never votes or merges family evidence."""

    def synthesize(self, reports: list[dict[str, Any]], symbol: str | None = None) -> dict[str, Any]:
        if not isinstance(reports, list):
            raise ValueError("family manager reports must be a list")
        by_family: dict[str, dict[str, Any]] = {}
        observed_symbols = set()
        for report in reports:
            if not isinstance(report, dict) or report.get("family") not in FAMILIES:
                raise ValueError("all synthesis inputs must be valid family-manager reports")
            family = report["family"]
            if report.get("manager_id") != FAMILY_SPECS[family]["manager_id"]:
                raise ValueError("opportunity synthesis received a mismatched family-manager identity")
            if report.get("signal_emission") != "DISABLED" or report.get("trading") != "DISABLED":
                raise ValueError("opportunity synthesis accepts research-only manager reports")
            if family in by_family:
                raise ValueError("duplicate family report in one opportunity synthesis")
            report_symbol = report.get("snapshot", {}).get("symbol")
            if report_symbol:
                observed_symbols.add(str(report_symbol).upper())
            by_family[family] = report
        if len(observed_symbols) > 1:
            raise ValueError("cross-family synthesis cannot mix different symbols")
        normalized_symbol = (symbol or (next(iter(observed_symbols)) if observed_symbols else None))
        if normalized_symbol and observed_symbols and normalized_symbol.upper() not in observed_symbols:
            raise ValueError("requested synthesis symbol does not match family reports")

        scenarios = []
        directional = set()
        observed_directions = set()
        missing = []
        for family in FAMILIES:
            report = by_family.get(family)
            if report is None:
                missing.append(family)
                scenarios.append({
                    "family": family,
                    "status": "NO_MANAGER_REPORT",
                    "candidate_direction": "UNKNOWN",
                    "scenario": None,
                    "report_ref": None,
                })
                continue
            candidate = report.get("candidate", {})
            direction = str(candidate.get("direction", "WAIT")).upper()
            if direction in {"BUY", "SELL"}:
                directional.add(direction)
                observed_directions.add(direction)
            elif direction == "WAIT":
                observed_directions.add("WAIT")
            exit_plan = report.get("risk_exit_review", {})
            scenarios.append({
                "family": family,
                "status": report.get("manager_status", "UNKNOWN"),
                "candidate_direction": direction,
                "horizon": candidate.get("horizon"),
                "reference_price": candidate.get("reference_price"),
                "stop_loss": exit_plan.get("stop_loss"),
                "take_profit": exit_plan.get("take_profit"),
                "risk_geometry_status": exit_plan.get("status", "UNKNOWN"),
                "snapshot_id": report.get("snapshot", {}).get("snapshot_id"),
                "snapshot_timestamp": report.get("snapshot", {}).get("source_timestamp"),
                "report_ref": report.get("report_id"),
            })

        if not directional:
            alignment = "NO_DIRECTIONAL_CANDIDATE"
        elif directional == {"BUY", "SELL"}:
            alignment = "HORIZON_DIVERGENCE"
        elif len(directional) == 1 and len(by_family) < len(FAMILIES):
            alignment = "INSUFFICIENT_CROSS_FAMILY_COVERAGE"
        elif len(directional) == 1 and observed_directions != directional:
            alignment = "MIXED_DIRECTIONAL_AND_WAIT"
        elif len(directional) == 1:
            alignment = "DIRECTIONAL_ALIGNMENT_OBSERVED"
        else:
            alignment = "INSUFFICIENT_CROSS_FAMILY_COVERAGE"

        return {
            "synthesizer_id": "SUPER-TRADER-SYNTHESIZER-001",
            "synthesizer_version": "0.1.0",
            "symbol": normalized_symbol,
            "status": "COMPLETE" if not missing else "PARTIAL",
            "family_coverage": len(by_family),
            "missing_families": missing,
            "alignment_state": alignment,
            "family_scenarios": scenarios,
            "interpretation": (
                "This is a scenario map, not a majority vote. Family evidence, "
                "snapshots, stop/target policies and uncertainty remain separate."
            ),
            "cross_family_price_comparison": "NOT_PERFORMED_ACROSS_INDEPENDENT_TIMEFRAME_SNAPSHOTS",
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }


FAMILY_MANAGERS = {family: FamilyManager(family) for family in FAMILIES}
