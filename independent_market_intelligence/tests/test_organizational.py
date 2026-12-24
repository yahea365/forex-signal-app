from datetime import datetime, timezone
import sqlite3

import pytest

from app.research.organizational import (
    CENTRAL_ROLES,
    FAMILY_EXIT_UNITS,
    FAMILY_SPECS,
    FAMILIES,
    FamilyManager,
    FamilyExitPlanRegistry,
    FamilyRiskExitUnit,
    OrganizationReportRegistry,
    OpportunitySynthesizer,
    build_organization_manifest,
    arbitrate_family_reports,
)


def _snapshot(n=80):
    candles = []
    price = 1.1000
    for i in range(n):
        price += 0.00012 if i % 4 else -0.00003
        candles.append({
            "timestamp": 1_800_000_000 + i * 300,
            "open": price - 0.00005,
            "high": price + 0.0008,
            "low": price - 0.0008,
            "close": price,
        })

    class Snapshot:
        snapshot_id = "org-snapshot-001"
        symbol = "EURUSD"
        timeframe = "M5"
        source = "test-fixture"
        source_timestamp = datetime(2026, 12, 20, tzinfo=timezone.utc).isoformat()

    result = Snapshot()
    result.candles = candles
    return result


def _lane(family="SCALP"):
    return {
        "family": family,
        "candidate_direction": "BUY",
        "reference_price": 1.11,
        "horizon": "intraday",
        "opportunity_status": "RESEARCH_CANDIDATE_GATE_INCOMPLETE",
        "decision": "RESEARCH_CANDIDATE_RETAINED",
        "rationale": "test candidate only",
        "specialists": [
            {"specialist": "News Analyst", "status": "CONTEXT_MISSING",
             "findings": ["News evidence unavailable."]},
            {"specialist": "Technical Specialist", "status": "PASS", "findings": []},
        ],
        "gate_result": {"approved": False, "failed": ["OOS evidence missing"]},
        "failed_critical_specialists": ["Quant Statistician"],
        "risk_exit_plan": {"engine_id": "RISK-EXIT-ENGINE-001", "status": "UNAVAILABLE"},
    }


def test_manifest_contains_five_organizational_families_and_central_governance():
    manifest = build_organization_manifest()
    assert tuple(manifest["families"]) == (*FAMILIES, "INDEPENDENT_AI")
    assert manifest["organizational_family_count"] == 5
    assert manifest["families"]["INDEPENDENT_AI"]["family_id"] == "FAMILY-INDEPENDENT-AI-001"
    assert manifest["families"]["INDEPENDENT_AI"]["risk_exit_unit"] is None
    assert manifest["families"]["INDEPENDENT_AI"]["signal_emission"] == "DISABLED"
    assert len(CENTRAL_ROLES) >= 12
    assert manifest["governance"]["signal_emission"] == "DISABLED"
    assert manifest["governance"]["broker_and_order_routing"] == "DISABLED"
    assert manifest["executive"]["chief_id"] == "CHIEF-DECISION-ENGINEER-001"
    assert manifest["executive"]["is_single_executive_authority"] is True
    assert manifest["organization_chart"]["single_final_authority"] is True
    assert manifest["organization_chart"]["peer_family_voting"] is False
    assert manifest["organization_chart"]["family_reporting_path"] == "SPECIALISTS_TO_FAMILY_MANAGER_TO_CHIEF_TO_ORGANIZATION_OUTPUT"
    assert len(manifest["signal_decision_flow"]) == 4
    assert len(manifest["innovation_flow"]) == 6
    assert manifest["external_ai_role"]["role"] == "FIFTH_ADVISORY_AND_FOUR_HORIZON_CANDIDATE_FAMILY"
    assert manifest["operating_cadence"]["nightly_audit"]["default_local_time"] == "22:30"
    for family in FAMILIES:
        spec = manifest["families"][family]
        assert spec["manager"]["authority"] == "FAMILY_REVIEW_AND_REPORT_ONLY"
        assert spec["risk_exit_unit"]["independent_evidence_ledger"] is True
        assert spec["risk_exit_unit"]["validation_status"] == "UNVALIDATED_RESEARCH_POLICY"
        assert spec["cross_family_parameter_borrowing"] == "FORBIDDEN"


def test_each_family_has_a_distinct_family_locked_exit_unit():
    assert set(FAMILY_EXIT_UNITS) == set(FAMILIES)
    unit_ids = {FAMILY_SPECS[family]["exit_unit_id"] for family in FAMILIES}
    policy_versions = {FAMILY_SPECS[family]["exit_policy_version"] for family in FAMILIES}
    assert len(unit_ids) == 4
    assert len(policy_versions) == 4
    with pytest.raises(ValueError, match="cannot process another"):
        FamilyRiskExitUnit("SCALP").plan(
            family="SWING", direction="BUY", entry_price=1.1, candles=_snapshot().candles
        )


def test_family_manager_preserves_dissent_and_never_issues_signal():
    snapshot = _snapshot()
    manager = FamilyManager("SCALP")
    report = manager.review(
        snapshot,
        _lane(),
        scanner_suite={
            "suite_id": "scanner-suite-test",
            "suite_status": "PARTIAL",
            "scanner_count": 2,
            "completed_scanners": 1,
            "unavailable_scanners": 1,
            "scanners": [
                {"scanner_id": "MOMENTUM", "status": "COMPLETED"},
                {"scanner_id": "VOLATILITY", "status": "INSUFFICIENT_OR_INVALID_INPUT"},
            ],
        },
        persist=False,
    )
    assert report["manager_id"] == FAMILY_SPECS["SCALP"]["manager_id"]
    assert report["manager_authority"] == "FAMILY_REVIEW_AND_REPORT_ONLY"
    assert report["decision_authority"] == "CHIEF_DECISION_ENGINEER_ONLY"
    assert report["signal_emission"] == "DISABLED"
    assert report["trading"] == "DISABLED"
    assert report["scanner_review"]["suite_id"] == "scanner-suite-test"
    assert report["manager_status"] == "REVIEW_COMPLETE_WITH_SCANNER_GAPS"
    assert report["manager_recommendation"] == "FOR_CHIEF_REVIEW_WITH_SCANNER_GAPS"
    assert report["specialist_dissent"][0]["specialist"] == "News Analyst"
    assert report["manager_escalation_packet"]["recipient"] == "CHIEF-DECISION-ENGINEER-001"
    assert report["manager_escalation_packet"]["execution"] == "RESEARCH_ONLY_NO_ORDER_NO_EXECUTION"
    assert report["tool_usage_context"][0]["tool_id"] == "MOMENTUM"
    assert report["risk_exit_review"]["engine_id"] == "SCALP-RISK-EXIT-001"
    assert report["risk_exit_review"]["unit_policy_version"] == "SCALP-EXIT-POLICY-0.1.1"


def test_manager_rejects_another_familys_lane():
    with pytest.raises(ValueError, match="cannot review another"):
        FamilyManager("SCALP").review(_snapshot(), _lane("SWING"), persist=False)


def test_manager_fails_closed_when_snapshot_has_no_ohlc():
    class MetadataOnly:
        snapshot_id = "metadata-only"
        symbol = "EURUSD"
        timeframe = "M5"
        source = "test"
        source_timestamp = datetime(2026, 12, 20, tzinfo=timezone.utc).isoformat()
        candles = []

    report = FamilyManager("SCALP").review(MetadataOnly(), _lane(), persist=False)
    assert report["manager_status"] == "PARTIAL_INPUT"
    assert report["manager_recommendation"] == "ABSTAIN_INCOMPLETE_SNAPSHOT"
    assert report["snapshot"]["hash_scope"] == "METADATA_ONLY_INCOMPLETE"
    assert report["risk_exit_review"]["stop_loss"] is None
    assert report["risk_exit_review"]["take_profit"] is None


def test_append_only_report_registry_is_idempotent_and_family_scoped(tmp_path):
    registry = OrganizationReportRegistry(str(tmp_path / "organization.sqlite3"))
    report = FamilyManager("SWING").review(_snapshot(), _lane("SWING"), persist=False)
    first = registry.append(report)
    replay = registry.append(report)
    assert first["report_id"] == replay["report_id"]
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True
    listed = registry.list("SWING")
    assert len(listed) == 1
    assert listed[0]["report_id"] == first["report_id"]
    assert registry.get(first["report_id"])["family"] == "SWING"
    assert registry.list("SCALP") == []


def test_report_registry_rejects_signal_authority_and_mutation(tmp_path):
    registry = OrganizationReportRegistry(str(tmp_path / "organization.sqlite3"))
    report = FamilyManager("MULTI_DAY").review(_snapshot(), _lane("MULTI_DAY"), persist=False)
    unsafe = {**report, "signal_emission": "ENABLED"}
    with pytest.raises(ValueError, match="non-executable"):
        registry.append(unsafe)

    stored = registry.append(report)
    with sqlite3.connect(registry.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute(
                "UPDATE family_manager_reports SET report_json=? WHERE report_id=?",
                ("{}", stored["report_id"]),
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM family_manager_reports WHERE report_id=?", (stored["report_id"],))


def test_report_registry_detects_manual_content_tampering(tmp_path):
    registry = OrganizationReportRegistry(str(tmp_path / "organization.sqlite3"))
    report = FamilyManager("FUTURE_TURNING_POINT").review(
        _snapshot(), _lane("FUTURE_TURNING_POINT"), persist=False
    )
    stored = registry.append(report)
    with sqlite3.connect(registry.path) as db:
        db.execute("DROP TRIGGER family_reports_no_update")
        db.execute(
            "UPDATE family_manager_reports SET report_json=? WHERE report_id=?",
            ('{"tampered":true}', stored["report_id"]),
        )
    with pytest.raises(RuntimeError, match="integrity"):
        registry.get(stored["report_id"])



def test_super_trader_synthesizes_scenarios_without_majority_voting():
    snapshot = _snapshot()
    reports = []
    for family in FAMILIES:
        lane = _lane(family)
        if family == "FUTURE_TURNING_POINT":
            lane["candidate_direction"] = "SELL"
        reports.append(FamilyManager(family).review(snapshot, lane, persist=False))

    synthesis = OpportunitySynthesizer().synthesize(reports, symbol="EURUSD")
    assert synthesis["status"] == "COMPLETE"
    assert synthesis["family_coverage"] == 4
    assert synthesis["alignment_state"] == "HORIZON_DIVERGENCE"
    assert synthesis["signal_emission"] == "DISABLED"
    assert synthesis["trading"] == "DISABLED"
    assert len(synthesis["family_scenarios"]) == 4
    assert synthesis["cross_family_price_comparison"].startswith("NOT_PERFORMED")
    assert synthesis["decision_authority"] == "CHIEF_DECISION_ENGINEER_ONLY"


def test_super_trader_marks_missing_family_as_partial_not_consensus():
    report = FamilyManager("SCALP").review(_snapshot(), _lane(), persist=False)
    synthesis = OpportunitySynthesizer().synthesize([report], symbol="EURUSD")
    assert synthesis["status"] == "PARTIAL"
    assert synthesis["family_coverage"] == 1
    assert set(synthesis["missing_families"]) == set(FAMILIES) - {"SCALP"}
    assert synthesis["alignment_state"] == "INSUFFICIENT_CROSS_FAMILY_COVERAGE"


def test_super_trader_rejects_duplicate_or_cross_symbol_reports():
    snapshot = _snapshot()
    report = FamilyManager("SCALP").review(snapshot, _lane(), persist=False)
    with pytest.raises(ValueError, match="duplicate family"):
        OpportunitySynthesizer().synthesize([report, report])
    other = FamilyManager("SWING").review(snapshot, _lane("SWING"), persist=False)
    other["snapshot"] = {**other["snapshot"], "symbol": "GBPUSD"}
    with pytest.raises(ValueError, match="different symbols"):
        OpportunitySynthesizer().synthesize([report, other])



def test_each_family_manager_persists_exit_plans_to_its_own_ledger(tmp_path):
    scalp_ledger = FamilyExitPlanRegistry(
        str(tmp_path / "scalp-exits.sqlite3"), "SCALP"
    )
    swing_ledger = FamilyExitPlanRegistry(
        str(tmp_path / "swing-exits.sqlite3"), "SWING"
    )
    snapshot = _snapshot()
    scalp_report = FamilyManager("SCALP", exit_registry=scalp_ledger).review(
        snapshot, _lane("SCALP"), persist=False
    )
    swing_report = FamilyManager("SWING", exit_registry=swing_ledger).review(
        snapshot, _lane("SWING"), persist=False
    )
    assert scalp_report["risk_exit_review"]["plan_id"].startswith("FEP-SCALP-")
    assert swing_report["risk_exit_review"]["plan_id"].startswith("FEP-SWING-")
    assert len(scalp_ledger.list()) == 1
    assert len(swing_ledger.list()) == 1
    assert scalp_ledger.list()[0]["family"] == "SCALP"
    assert swing_ledger.list()[0]["family"] == "SWING"
    with pytest.raises(ValueError, match="does not belong"):
        scalp_ledger.append(swing_report["risk_exit_review"], swing_report["snapshot"])


def test_exit_plan_ledger_is_append_only_and_replay_safe(tmp_path):
    ledger = FamilyExitPlanRegistry(str(tmp_path / "turning.sqlite3"), "FUTURE_TURNING_POINT")
    snapshot = _snapshot()
    report = FamilyManager("FUTURE_TURNING_POINT", exit_registry=ledger).review(
        snapshot, _lane("FUTURE_TURNING_POINT"), persist=False
    )
    first = ledger.append(report["risk_exit_review"], report["snapshot"])
    replay = ledger.append(report["risk_exit_review"], report["snapshot"])
    assert first["plan_id"] == replay["plan_id"]
    assert first["idempotent_replay"] is True or replay["idempotent_replay"] is True
    assert ledger.list()[0]["plan_sha256"] == first["plan_sha256"]
    with sqlite3.connect(ledger.path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("DELETE FROM family_exit_plans WHERE plan_id=?", (first["plan_id"],))



def test_super_trader_does_not_call_buy_plus_wait_full_alignment():
    snapshot = _snapshot()
    reports = []
    for family in FAMILIES:
        lane = _lane(family)
        if family == "FUTURE_TURNING_POINT":
            lane["candidate_direction"] = "WAIT"
        reports.append(FamilyManager(family).review(snapshot, lane, persist=False))
    synthesis = OpportunitySynthesizer().synthesize(reports, symbol="EURUSD")
    assert synthesis["alignment_state"] == "MIXED_DIRECTIONAL_AND_WAIT"



def test_replaying_identical_family_review_does_not_duplicate_ledgers(tmp_path):
    report_ledger = OrganizationReportRegistry(str(tmp_path / "reports.sqlite3"))
    exit_ledger = FamilyExitPlanRegistry(str(tmp_path / "scalp-exit.sqlite3"), "SCALP")
    manager = FamilyManager("SCALP", report_registry=report_ledger, exit_registry=exit_ledger)
    snapshot = _snapshot()
    first = manager.review(snapshot, _lane(), persist=True)
    second = manager.review(snapshot, _lane(), persist=True)
    assert first["report_id"] == second["report_id"]
    assert second["idempotent_replay"] is True
    assert len(report_ledger.list("SCALP")) == 1
    assert len(exit_ledger.list()) == 1



def test_chief_arbitrates_each_family_independently_without_majority_vote():
    snapshot = _snapshot()
    reports = []
    for family in FAMILIES:
        lane = _lane(family)
        if family == "FUTURE_TURNING_POINT":
            lane["candidate_direction"] = "SELL"
        report = FamilyManager(family).review(snapshot, lane, persist=False)
        report["manager_status"] = "REVIEW_COMPLETE"
        report["gate_result"] = {"approved": True, "failed": []}
        report["risk_exit_review"] = {
            "status": "RESEARCH_PLAN_AVAILABLE",
            "policy_validation": "SCIENTIFICALLY_APPROVED",
            "plan_id": "FEP-" + family + "-TEST",
        }
        report["candidate"]["chief_preliminary_direction"] = lane["candidate_direction"]
        reports.append(report)

    synthesis = OpportunitySynthesizer().synthesize(reports, symbol="EURUSD")
    result = arbitrate_family_reports(reports, synthesis)
    by_family = {item["family"]: item for item in result["family_decisions"]}
    assert by_family["SCALP"]["shadow_direction"] == "BUY"
    assert by_family["SWING"]["shadow_direction"] == "BUY"
    assert by_family["MULTI_DAY"]["shadow_direction"] == "BUY"
    assert by_family["FUTURE_TURNING_POINT"]["shadow_direction"] == "SELL"
    assert synthesis["alignment_state"] == "HORIZON_DIVERGENCE"
    assert result["signal_emission"] == "DISABLED"
    assert result["trading"] == "DISABLED"


def test_chief_never_accepts_manager_report_when_scientific_gates_are_incomplete():
    snapshot = _snapshot()
    reports = [
        FamilyManager(family).review(snapshot, _lane(family), persist=False)
        for family in FAMILIES
    ]
    synthesis = OpportunitySynthesizer().synthesize(reports, symbol="EURUSD")
    result = arbitrate_family_reports(reports, synthesis)
    assert all(item["shadow_direction"] == "WAIT" for item in result["family_decisions"])
    assert all("Scientific or critical evidence gates" in " ".join(item["reasons"])
               for item in result["family_decisions"])



def test_family_manager_dispatches_scanners_under_its_own_scope(monkeypatch):
    from app.research import organizational

    def fake_scan(snapshot):
        return {
            "suite_id": "fake-suite",
            "snapshot_id": snapshot.snapshot_id,
            "suite_status": "COMPLETED",
            "scanners": [],
        }

    monkeypatch.setattr(organizational, "run_specialist_scanners", fake_scan)
    result = FamilyManager("SWING").scan(_snapshot())
    assert result["dispatch_scope"] == "SWING"
    assert result["dispatching_family_manager"] == FAMILY_SPECS["SWING"]["manager_id"]
    assert result["snapshot_id"] == "org-snapshot-001"
    assert result["signal_voting"] == "FORBIDDEN"
    assert result["signal_emission"] == "DISABLED"


def test_family_manager_scan_returns_none_for_incomplete_snapshot():
    class MetadataOnly:
        snapshot_id = "no-candles"
        def validate(self):
            return None

    assert FamilyManager("SCALP").scan(MetadataOnly()) is None



def test_chief_can_review_partial_scanner_coverage_but_keeps_warning():
    snapshot = _snapshot()
    report = FamilyManager("SCALP").review(
        snapshot,
        _lane("SCALP"),
        scanner_suite={
            "suite_id": "partial",
            "suite_status": "PARTIAL",
            "scanners": [{"scanner_id": "one", "status": "COMPLETED"}],
        },
        persist=False,
    )
    assert report["manager_status"] == "REVIEW_COMPLETE_WITH_SCANNER_GAPS"
    report["gate_result"] = {"approved": True, "failed": []}
    report["risk_exit_review"] = {
        "status": "RESEARCH_PLAN_AVAILABLE",
        "policy_validation": "SCIENTIFICALLY_APPROVED",
    }
    report["candidate"]["chief_preliminary_direction"] = "BUY"
    result = arbitrate_family_reports([report])
    scalp = next(item for item in result["family_decisions"] if item["family"] == "SCALP")
    assert scalp["shadow_direction"] == "BUY"
    assert scalp["status"] == "SHADOW_RESEARCH_ACCEPTED_WITH_GAPS"
    assert scalp["warnings"]



def test_chief_rejects_unvalidated_family_exit_policy_even_when_other_gates_pass():
    snapshot = _snapshot()
    reports = []
    for family in FAMILIES:
        report = FamilyManager(family).review(snapshot, _lane(family), persist=False)
        report["manager_status"] = "REVIEW_COMPLETE"
        report["gate_result"] = {"approved": True, "failed": []}
        report["candidate"]["chief_preliminary_direction"] = "BUY"
        report["risk_exit_review"] = {
            "status": "RESEARCH_PLAN_AVAILABLE",
            "policy_validation": "UNVALIDATED_RESEARCH_POLICY",
        }
        reports.append(report)
    result = arbitrate_family_reports(reports)
    assert all(item["shadow_direction"] == "WAIT" for item in result["family_decisions"])
    assert all(
        "independent scientific approval" in " ".join(item["reasons"])
        for item in result["family_decisions"]
    )



def test_family_dispatch_profiles_encode_different_analysis_depths_without_claiming_runtime_sla():
    manifest = build_organization_manifest()
    families = manifest["families"]
    assert families["SCALP"]["dispatch_profile"]["priority"] == "HIGHEST"
    assert families["SCALP"]["dispatch_profile"]["analysis_depth"] == "FAST_SCREEN_THEN_TARGETED_DEEPENING"
    assert families["SWING"]["dispatch_profile"]["analysis_depth"] == "MULTI_STAGE_STRUCTURAL_REVIEW"
    assert families["MULTI_DAY"]["dispatch_profile"]["analysis_depth"] == "DEEP_MULTI_TIMEFRAME_AND_MACRO"
    assert families["FUTURE_TURNING_POINT"]["dispatch_profile"]["analysis_depth"] == "DEEP_ADVERSARIAL_STRUCTURAL_RESEARCH"
    assert all(
        item["dispatch_profile"]["profile_enforcement"] == "PRIORITY_RUNTIME_ENFORCED_ANALYSIS_DEPTH_DECLARATIVE"
        for family in FAMILIES
        for item in [families[family]]
    )



def test_family_manager_quarantines_late_results_from_chief_acceptance():
    report = FamilyManager("SCALP").review(
        _snapshot(),
        _lane("SCALP"),
        scanner_suite={
            "suite_id": "scanner-suite-late",
            "suite_status": "COMPLETED",
            "scanner_count": 1,
            "completed_scanners": 1,
            "unavailable_scanners": 0,
            "scanners": [{"scanner_id": "MOMENTUM", "status": "COMPLETED"}],
            "deadline_status": "LATE",
            "dispatch_priority": 0,
            "deadline_budget_seconds": 0.001,
            "elapsed_seconds_before_manager_review": 0.01,
        },
        persist=False,
    )
    assert report["manager_status"] == "LATE_RESEARCH_ONLY"
    assert report["manager_recommendation"] == "RETAIN_LATE_RESULT_FOR_RESEARCH_ONLY"
    assert report["scanner_review"]["deadline_status"] == "LATE"
    decision = arbitrate_family_reports([report])["family_decisions"][0]
    assert decision["shadow_direction"] == "WAIT"
    assert "did not complete a review" in " ".join(decision["reasons"])



def test_family_ai_specialist_rosters_are_distinct_and_never_grant_decision_authority():
    from app.research.organizational import FAMILY_AI_ROLE_ASSIGNMENTS, build_family_team_manifest

    manifests = {family: build_family_team_manifest(family) for family in FAMILIES}
    assert set(manifests) == set(FAMILIES)
    assert manifests["SCALP"]["specialist_roles"] != manifests["MULTI_DAY"]["specialist_roles"]
    for family, manifest in manifests.items():
        roles = {item["role"] for item in manifest["specialist_roles"]}
        assert roles == set(FAMILY_AI_ROLE_ASSIGNMENTS[family])
        assert all(item["provider_status"] == "NO_APPROVED_PROVIDER" for item in manifest["specialist_roles"])
        assert all(item["authority"] == "ADVISORY_EVIDENCE_NO_VOTE_NO_VETO"
                   for item in manifest["specialist_roles"])
        assert manifest["cross_family_evidence_borrowing"] == "FORBIDDEN"
        assert manifest["signal_emission"] == "DISABLED"


def test_family_ai_specialist_roster_reports_operator_approved_provider_without_claiming_model_health():
    from app.research.organizational import build_family_team_manifest

    manifest = build_family_team_manifest("SCALP", {"approved-provider"})
    assert all(item["provider_status"] == "APPROVED_PROVIDER_PRESENT_ROLE_CAPABILITY_UNVERIFIED" for item in manifest["specialist_roles"])
    assert all(item["provider_ids"] == ["approved-provider"] for item in manifest["specialist_roles"])
    assert manifest["production_promotion"] == "FORBIDDEN"

def test_organization_manifest_places_three_detection_systems_and_independent_governance_roles():
    from app.research.organizational import DETECTION_SYSTEMS, build_family_team_manifest

    manifest = build_organization_manifest()
    assert len(DETECTION_SYSTEMS) == 3
    assert {item["system_id"] for item in manifest["detection_systems"]} == {
        "IMI-DETECTION-TECHNICAL-SUITE-001",
        "IMI-DETECTION-OPPORTUNITY-DISCOVERY-001",
        "IMI-DETECTION-TURNING-POINT-001",
    }
    governance = manifest["detection_governance"]
    assert governance["relationship"] == "PARALLEL_EVIDENCE_PATHS_NOT_MAJORITY_VOTE"
    assert governance["data_independence"].startswith("SHARED_VERIFIED_SNAPSHOT")
    roles = {item["role_id"]: item for item in manifest["central_roles"]}
    assert roles["INVENTION-EVALUATOR-001"]["independent_from_inventor"] is True
    assert "NIGHTLY-EVALUATOR-001" in roles
    assert "WEEKLY-QUALITY-OFFICE-001" in roles
    assert manifest["invention_governance"]["inventor_may_evaluate_own_invention"] is False
    assert manifest["invention_governance"]["independent_certification"] == "FINAL_CHAIN_AND_INDEPENDENT_REVIEW_REQUIRED"
    assert manifest["invention_governance"]["independent_certifier_role"] == "INDEPENDENT-SCIENTIFIC-REVIEWER-001"
    assert "INDEPENDENT-SCIENTIFIC-REVIEWER-001" in roles
    assert manifest["operating_cadence"]["nightly_audit"]["includes_organization_wide_self_audit"] is True
    assert manifest["operating_cadence"]["weekly_quality_office"]["day_of_week"] == "SUNDAY"
    for family in FAMILIES:
        team = build_family_team_manifest(family)
        assert any("RESEARCH_NEED_DETECTOR" == role for role in __import__(
            "app.research.organizational", fromlist=["FAMILY_SPECS"]
        ).FAMILY_SPECS[family]["specialists"])
        assert any(item["system_id"] == "IMI-DETECTION-TECHNICAL-SUITE-001"
                   for item in team["detection_systems"])
    turning = build_family_team_manifest("FUTURE_TURNING_POINT")
    assert any(item["system_id"] == "IMI-DETECTION-TURNING-POINT-001"
               for item in turning["detection_systems"])
    assert all(item["system_id"] != "IMI-DETECTION-TURNING-POINT-001"
               for family in ("SCALP", "SWING", "MULTI_DAY")
               for item in build_family_team_manifest(family)["detection_systems"])


def test_independent_ai_family_has_four_scopes_and_no_operational_authority():
    from app.research.organizational import build_family_team_manifest
    team = build_family_team_manifest("INDEPENDENT_AI")
    assert team["family_id"] == "FAMILY-INDEPENDENT-AI-001"
    assert {item["scope_id"] for item in team["scopes"]} == {"AI-SCOPE-SCALP-001", "AI-SCOPE-SWING-001", "AI-SCOPE-MULTI-DAY-001", "AI-SCOPE-TURNING-POINT-001"}
    assert all(item["provider_status"] == "NOT_CONNECTED" for item in team["specialist_roles"])
    assert team["signal_emission"] == "DISABLED"
    assert team["broker_and_order_routing"] == "DISABLED"
    assert team["production_promotion"] == "FORBIDDEN"
