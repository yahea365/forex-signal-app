from app.data.providers.disabled import DisabledMarketDataProvider
from app.research.engines import ENGINES
from app.research.family_contract import FAMILY_TIMEFRAMES
from app.research.decision_council import ChiefDecisionEngineer
import math
import time

from app.research.organizational import (
    FamilyManager, FAMILIES, OpportunitySynthesizer, arbitrate_family_reports,
)


FAMILY_DISPATCH_PRIORITY = {
    "SCALP": 0,
    "SWING": 1,
    "MULTI_DAY": 2,
    "FUTURE_TURNING_POINT": 3,
}

# These are supplementary context frames for analysis, not primary family
# execution timeframes. Primary mapping is owned by family_contract.FAMILY_TIMEFRAMES.
FAMILY_CONTEXT_TIMEFRAMES = {
    "SCALP": ("M15", "H1"),
    "SWING": ("M15", "H4", "D1"),
    "MULTI_DAY": ("H4", "W1"),
    "FUTURE_TURNING_POINT": ("M5", "H1", "H4"),
}


class ResearchDirector:
    """One chief arbiter, with independent data lanes for each forecast horizon."""

    def __init__(self, provider=None, chief_engineer=None, specialist_evidence_registry=None,
                 organization_registry=None, family_exit_registries=None,
                 snapshot_registry=None, outcome_candidate_capture=None):
        self.provider = provider or DisabledMarketDataProvider()
        self.chief_engineer = chief_engineer or ChiefDecisionEngineer()
        self.specialist_evidence_registry = specialist_evidence_registry
        self.organization_registry = organization_registry
        self.snapshot_registry = snapshot_registry
        self.outcome_candidate_capture = outcome_candidate_capture
        self.super_trader = OpportunitySynthesizer()
        exit_registries = family_exit_registries or {}
        self.family_managers = {
            family: FamilyManager(
                family, report_registry=organization_registry,
                exit_registry=exit_registries.get(family),
            )
            for family in FAMILIES
        }

    def run(self, symbols=("EURUSD", "GBPUSD", "USDJPY"), timeframe=None,
            family_timeframes=None, family_context_timeframes=None,
            family_deadlines_seconds=None):
        """Fetch a horizon-appropriate immutable snapshot for each family.

        Explicit timeframe preserves legacy single-timeframe research runs.
        Normal runs use separate M5/H1/D1/M15 data lanes. No family borrows
        another family's snapshot or silently falls back to a different period.
        """
        mapping = dict(FAMILY_TIMEFRAMES)
        if family_timeframes is not None:
            if not isinstance(family_timeframes, dict):
                raise ValueError("family_timeframes must be a mapping")
            unknown = set(family_timeframes) - set(ENGINES)
            if unknown:
                raise ValueError("unknown family in family_timeframes: " + ", ".join(sorted(unknown)))
            for family, value in family_timeframes.items():
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"timeframe for {family} must be a non-empty string")
                mapping[family] = value.strip().upper()
        context_mapping = {family: list(values) for family, values in FAMILY_CONTEXT_TIMEFRAMES.items()}
        if family_context_timeframes is not None:
            if not isinstance(family_context_timeframes, dict):
                raise ValueError("family_context_timeframes must be a mapping")
            unknown = set(family_context_timeframes) - set(ENGINES)
            if unknown:
                raise ValueError("unknown family in family_context_timeframes: " + ", ".join(sorted(unknown)))
            for family, values in family_context_timeframes.items():
                if not isinstance(values, (list, tuple)) or any(not isinstance(value, str) or not value.strip() for value in values):
                    raise ValueError(f"context timeframes for {family} must be a list of non-empty strings")
                context_mapping[family] = list(dict.fromkeys(value.strip().upper() for value in values))
        if timeframe is not None:
            if not isinstance(timeframe, str) or not timeframe.strip():
                raise ValueError("timeframe must be a non-empty string")
            mapping = {family: timeframe.strip().upper() for family in ENGINES}

        deadline_budgets = {}
        if family_deadlines_seconds is not None:
            if not isinstance(family_deadlines_seconds, dict):
                raise ValueError("family_deadlines_seconds must be a mapping")
            unknown = set(family_deadlines_seconds) - set(ENGINES)
            if unknown:
                raise ValueError("unknown family in family_deadlines_seconds: " + ", ".join(sorted(unknown)))
            for family, budget in family_deadlines_seconds.items():
                if isinstance(budget, bool) or not isinstance(budget, (int, float)):
                    raise ValueError(f"deadline for {family} must be a positive finite number")
                if not math.isfinite(float(budget)) or float(budget) <= 0:
                    raise ValueError(f"deadline for {family} must be a positive finite number")
                deadline_budgets[family] = float(budget)

        dispatch_order = sorted(ENGINES, key=lambda family: FAMILY_DISPATCH_PRIORITY.get(family, 99))
        results = []
        decisions = []
        super_trader_syntheses = []
        for symbol in symbols:
            symbol_manager_reports = []
            symbol_result_start = len(results)
            for family in dispatch_order:
                lane_started = time.monotonic()
                requested_timeframe = mapping[family]
                budget = deadline_budgets.get(family)
                if budget is not None and time.monotonic() - lane_started >= budget:
                    results.append({
                        "family": family, "symbol": symbol, "direction": "WAIT",
                        "candidate_direction": "WAIT", "data_status": "DEADLINE_EXPIRED_BEFORE_DISPATCH",
                        "requested_timeframe": requested_timeframe, "horizon": requested_timeframe,
                        "dispatch_priority": FAMILY_DISPATCH_PRIORITY[family],
                        "deadline_budget_seconds": budget, "elapsed_seconds": time.monotonic() - lane_started,
                        "rationale": "Family deadline expired before dispatch; no stale candidate was created.",
                        "reviews": [], "decision": "RETAIN_NO_RESULT",
                    })
                    continue
                expected_context = [item for item in context_mapping[family] if item != requested_timeframe]
                try:
                    snapshot = self.provider.latest(symbol, requested_timeframe)
                except Exception as exc:
                    results.append({
                        "family": family, "symbol": symbol,
                        "direction": "WAIT", "candidate_direction": "WAIT",
                        "data_status": "PROVIDER_ERROR",
                        "requested_timeframe": requested_timeframe,
                        "horizon": requested_timeframe,
                        "rationale": "Independent data lane failed: " + str(exc)[:300],
                        "reviews": [], "decision": "BLOCKED_PROVIDER_ERROR",
                    })
                    continue
                if snapshot is None:
                    results.append({
                        "family": family, "symbol": symbol, "direction": "WAIT",
                        "candidate_direction": "WAIT", "data_status": "NO_DATA",
                        "requested_timeframe": requested_timeframe,
                        "horizon": requested_timeframe,
                        "rationale": (
                            "No independent validated market-data snapshot for this family's "
                            "required timeframe; no fallback, price or signal was fabricated."
                        ),
                        "reviews": [], "decision": "BLOCKED_NO_MARKET_DATA",
                    })
                    continue
                try:
                    snapshot.validate()
                    if snapshot.symbol != symbol or snapshot.timeframe.upper() != requested_timeframe:
                        raise ValueError("provider snapshot symbol/timeframe does not match the requested independent lane")
                    stored_snapshot_payload = None
                    snapshot_storage_status = "NOT_CONFIGURED"
                    if self.snapshot_registry is not None and self.outcome_candidate_capture is not None:
                        try:
                            snapshot_payload = {
                                "snapshot_id": snapshot.snapshot_id,
                                "symbol": snapshot.symbol,
                                "timeframe": snapshot.timeframe,
                                "source": snapshot.source,
                                "source_timestamp": snapshot.source_timestamp,
                                "source_license_ref": getattr(snapshot, "source_license_ref", None) or "",
                                "provider_dataset_id": getattr(snapshot, "provider_dataset_id", None) or "",
                                "candles": list(snapshot.candles),
                            }
                            self.snapshot_registry.save(snapshot_payload)
                            stored_snapshot_payload = self.snapshot_registry.get(snapshot.snapshot_id)
                            snapshot_storage_status = "STORED_AND_CHECKSUM_VERIFIED"
                        except Exception as exc:
                            snapshot_storage_status = "SKIPPED_" + type(exc).__name__.upper()
                    context_snapshots = []
                    for context_timeframe in expected_context:
                        try:
                            context_snapshot = self.provider.latest(symbol, context_timeframe)
                            if context_snapshot is not None and context_snapshot.timeframe.upper() == context_timeframe:
                                context_snapshots.append(context_snapshot)
                        except Exception:
                            # Missing context is reported by the scanner; primary evidence remains usable.
                            continue
                    stored_specialist_evidence = (
                        self.specialist_evidence_registry.list(
                            snapshot_id=snapshot.snapshot_id, family=family, limit=100
                        ) if self.specialist_evidence_registry is not None else []
                    )
                    manager_scan = self.family_managers[family].scan(snapshot)
                    decision = self.chief_engineer.decide(
                        snapshot, context_snapshots=context_snapshots,
                        expected_context_timeframes=expected_context,
                        specialist_evidence=stored_specialist_evidence,
                        specialist_scans=manager_scan,
                    )
                    lane = decision["family_lanes"][family]
                    elapsed_before_manager = time.monotonic() - lane_started
                    deadline_status = (
                        "LATE" if budget is not None and elapsed_before_manager > budget
                        else "WITHIN_BUDGET" if budget is not None else "UNBOUNDED"
                    )
                    manager_scanner_suite = dict(decision.get("specialist_scans") or manager_scan or {})
                    manager_scanner_suite["deadline_status"] = deadline_status
                    manager_scanner_suite["dispatch_priority"] = FAMILY_DISPATCH_PRIORITY[family]
                    manager_scanner_suite["deadline_budget_seconds"] = budget
                    manager_scanner_suite["elapsed_seconds_before_manager_review"] = elapsed_before_manager
                    manager_report = self.family_managers[family].review(
                        snapshot, lane,
                        scanner_suite=manager_scanner_suite,
                        persist=True,
                    )
                    outcome_capture = (
                        self.outcome_candidate_capture(stored_snapshot_payload, manager_report)
                        if stored_snapshot_payload is not None and self.outcome_candidate_capture is not None
                        else {"status": "SKIPPED_SNAPSHOT_NOT_STORED", "registered": False}
                    )
                    outcome_capture["snapshot_storage_status"] = snapshot_storage_status
                    symbol_manager_reports.append(manager_report)
                    decisions.append({
                        "family": family,
                        "requested_timeframe": requested_timeframe,
                        "decision": decision,
                        "family_manager_report": manager_report,
                        "outcome_capture": outcome_capture,
                    })
                    results.append({
                        "family": family, "symbol": symbol,
                        "direction": lane["final_direction"],
                        "candidate_direction": lane["candidate_direction"],
                        "data_status": "VALID", "source": snapshot.source,
                        "source_timestamp": snapshot.source_timestamp,
                        "snapshot_id": snapshot.snapshot_id,
                        "requested_timeframe": requested_timeframe,
                        "horizon": lane["horizon"],
                        "rationale": "Final arbitration by the chief decision engineer. " + lane["decision"],
                        "reviews": lane["specialists"],
                        "decision": lane["decision"],
                        "gate_result": lane["gate_result"],
                        "scanner_suite_id": decision.get("specialist_scans", {}).get("suite_id"),
                        "family_manager_report": manager_report,
                        "outcome_capture": outcome_capture,
                        "manager_report_id": manager_report.get("report_id"),
                        "dispatch_priority": FAMILY_DISPATCH_PRIORITY[family],
                        "deadline_status": deadline_status,
                        "deadline_budget_seconds": budget,
                        "elapsed_seconds_before_manager_review": elapsed_before_manager,
                    })
                except (AttributeError, ValueError, KeyError, TypeError) as exc:
                    results.append({
                        "family": family, "symbol": symbol, "direction": "WAIT",
                        "candidate_direction": "WAIT", "data_status": "INVALID",
                        "requested_timeframe": requested_timeframe,
                        "horizon": requested_timeframe,
                        "rationale": "Snapshot rejected: " + str(exc),
                        "reviews": [], "decision": "BLOCKED_INVALID_SNAPSHOT",
                    })
            synthesis = self.super_trader.synthesize(symbol_manager_reports, symbol=symbol)
            if hasattr(self.chief_engineer, "arbitrate_family_reports"):
                chief_review = self.chief_engineer.arbitrate_family_reports(
                    symbol_manager_reports, synthesis
                )
            else:
                chief_review = arbitrate_family_reports(symbol_manager_reports, synthesis)
            synthesis["chief_arbitration"] = chief_review
            decisions_by_family = {
                item["family"]: item for item in chief_review["family_decisions"]
            }
            for result_item in results[symbol_result_start:]:
                if result_item.get("symbol") != symbol:
                    continue
                family_decision = decisions_by_family.get(result_item.get("family"), {})
                result_item["direction"] = family_decision.get("shadow_direction", "WAIT")
                result_item["chief_arbitration_status"] = family_decision.get("status", "WAIT")
                result_item["chief_arbitration_reasons"] = family_decision.get("reasons", [])
            super_trader_syntheses.append(synthesis)
        return {
            "mode": "CHIEF_ENGINEER_SHADOW_RESEARCH",
            "organization_id": "IMI-FOUR-FAMILY-ORGANIZATION-001",
            "family_management": "INDEPENDENT_MANAGER_REVIEW_AND_APPEND_ONLY_REPORTING",
            "decision_authority": "CHIEF_DECISION_ENGINEER_ONLY",
            "family_timeframes": mapping,
            "family_context_timeframes": context_mapping,
            "trading": "DISABLED",
            "items": results,
            "decisions": decisions,
            "super_trader_syntheses": super_trader_syntheses,
            "dispatch_policy": {
                "execution_order": dispatch_order,
                "priority_order": "SCALP_THEN_SWING_THEN_MULTI_DAY_THEN_FUTURE_TURNING_POINT",
                "deadline_budgets_seconds": deadline_budgets,
                "deadline_enforcement": "PRE_DISPATCH_SKIP_AND_POST_ANALYSIS_LATE_RESULT_QUARANTINE",
                "scanner_cancellation": "NOT_SUPPORTED_BY_SYNCHRONOUS_SCANNER_INTERFACE",
                "default_deadline": "UNBOUNDED_UNLESS_EXPLICITLY_CONFIGURED",
            },
            "timeframe_policy": (
                "Each family requires its own timeframe-specific snapshot. "
                "No silent fallback or cross-family snapshot borrowing. Context snapshots are point-in-time checked."
            ),
        }
