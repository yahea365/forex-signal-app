"""Two-week signal-volume and quality improvement objective for IMI.

Targets are explicit and measurable; they never force low-evidence signals into output.
Win rate is reported only from matured, auditable outcomes and is not guaranteed.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

@dataclass(frozen=True)
class SignalVolumeTarget:
    family: str
    minimum_per_day: int
    maximum_per_day: int | None
    quality_gate: str = "evidence_and_risk_complete"

@dataclass(frozen=True)
class OrganizationObjective:
    objective_id: str
    title: str
    start_date: date
    end_date: date
    target_win_rate_pct: float
    win_rate_basis: str
    nightly_review_time: str
    weekly_review_time: str
    signal_targets: tuple[SignalVolumeTarget, ...]
    mandate_audience: tuple[str, ...]
    report_recipients: tuple[str, ...]
    improvement_actions: tuple[str, ...]
    live_execution_enabled: bool = False

TWO_WEEK_OBJECTIVE = OrganizationObjective(
    objective_id="IMI-SIGNAL-VOLUME-QUALITY-14D-2026-12-25",
    title="Increase valid signal throughput while improving independently measured quality",
    start_date=date(2026, 12, 25),
    end_date=date(2027, 1, 8),
    target_win_rate_pct=70.0,
    win_rate_basis="matured_out_of_sample_signals_net_of_spread_commission_slippage_swap; "
                    "deduplicate signals; disclose sample size, horizon, pair and family; "
                    "unresolved outcomes excluded and reported separately",
    nightly_review_time="22:30 Europe/Berlin",
    weekly_review_time="Sunday 20:00 Europe/Berlin",
    signal_targets=(
        SignalVolumeTarget("SCALP", 15, 20),
        SignalVolumeTarget("SWING", 1, 3),
        SignalVolumeTarget("MULTI_DAY", 1, 1),
        SignalVolumeTarget("FUTURE_TURNING_POINT", 0, None,
                           "emit_when_structural_reversal_conditions_confirmed"),
    ),
    mandate_audience=("CHIEF_DECISION_ENGINEER", "ALL_FOUR_FAMILY_MANAGERS", "FIFTH_FAMILY_AI_ADVISOR_ALL_LEVELS"),
    report_recipients=("CHIEF_DECISION_ENGINEER", "ALL_FOUR_FAMILY_MANAGERS", "FIFTH_FAMILY_AI_ADVISOR_ALL_LEVELS", "EXTERNAL_AI_ADVISOR"),
    improvement_actions=(
        "identify_underperforming_tools_models_families_and_data_sources",
        "repair_or_recalibrate_tools_in_sandbox",
        "retire_tools_only_after_documented_independent_evaluation",
        "propose_new_indicators_models_science_or_data_tools",
        "fifth_family_ai_advises_all_four_families_chief_tools_and_objectives_without_decision_authority",
        "independent_evaluator_checks_provenance_leakage_oos_costs_reproducibility_and_failure_modes",
        "chief_records_adoption_rejection_or_followup_decision",
        "track_signal_volume_quality_abstentions_and_blockers_daily",
    ),
)

def objective_status(*,signals_by_family: dict[str, int], matured_win_rate_pct: float | None,
                    matured_sample_size: int, data_and_costs_validated: bool) -> dict:
    """Compare actual counts with target without relaxing evidence gates."""
    volume = {}
    for target in TWO_WEEK_OBJECTIVE.signal_targets:
        actual = int(signals_by_family.get(target.family, 0))
        volume[target.family] = {
            "actual": actual, "minimum": target.minimum_per_day,
            "maximum": target.maximum_per_day,
            "within_target": actual >= target.minimum_per_day and
                (target.maximum_per_day is None or actual <= target.maximum_per_day),
            "quality_gate": target.quality_gate,
        }
    quality_verified = data_and_costs_validated and matured_sample_size > 0 and matured_win_rate_pct is not None
    return {
        "objective_id": TWO_WEEK_OBJECTIVE.objective_id,
        "mandate_audience": list(TWO_WEEK_OBJECTIVE.mandate_audience),
        "report_recipients": list(TWO_WEEK_OBJECTIVE.report_recipients),
        "volume": volume,
        "win_rate_target_pct": TWO_WEEK_OBJECTIVE.target_win_rate_pct,
        "observed_matured_win_rate_pct": matured_win_rate_pct if quality_verified else None,
        "matured_sample_size": matured_sample_size,
        "win_rate_target_met": bool(quality_verified and matured_win_rate_pct >= 70.0),
        "quality_status": "MEASURED" if quality_verified else "NOT_YET_VERIFIABLE",
        "data_and_costs_validated": data_and_costs_validated,
        "must_not_force_low_quality_signals": True,
        "live_execution_enabled": False,
    }
