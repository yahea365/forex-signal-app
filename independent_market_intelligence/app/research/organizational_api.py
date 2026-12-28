"""Authenticated read-only organization and family-manager report API."""
from __future__ import annotations

import hmac
import os
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Query

from app.core.readiness import operational_readiness
from app.data.snapshot_registry import SnapshotRegistry
from app.signals import SignalStore

from app.research.organizational_self_audit import (
    OrganizationSelfAuditRegistry, audit_family_report,
)
from app.research.chief_ai_audit_registry import ChiefAIAuditReportRegistry
from app.research.weekly_quality_office import WeeklyQualityOfficeRegistry, build_weekly_quality_report
from app.research.nightly_executive_registry import NightlyExecutiveReportRegistry
from app.research.tool_specialization import ToolSpecializationRegistry
from app.research.final_chain_registry import FinalChainEvaluationRegistry
from app.research.outcome_ledger import OutcomeLedger
from app.research.invention_registry import InventionRegistry
from app.research.invention_evaluation_registry import InventionEvaluationRegistry
from app.research.tool_evidence_registry import ToolEvidenceRegistry
from app.research.chief_decision_registry import ChiefDecisionRegistry
from app.research.family_manager_decision_registry import FamilyManagerDecisionRegistry
from app.research.independent_ai_family import REGISTRY as INDEPENDENT_AI_REGISTRY
from app.research.organizational import (
    FAMILY_SPECS, FAMILIES, FamilyExitPlanRegistry, OrganizationReportRegistry,
    build_organization_manifest, build_family_team_manifest,
)

BASE = Path(__file__).resolve().parents[2]
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
# Rule-based live-data cards are written by the market scanner to signals.sqlite3.
# The separate active_signal_ledger.sqlite3 remains supported for legacy records.
SIGNAL_STORE = SignalStore(str(DATA_DIR / "signals.sqlite3"))
SNAPSHOT_REGISTRY = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3"))
REGISTRY = OrganizationReportRegistry(str(DATA_DIR / "organization_reports.sqlite3"))
SELF_AUDIT_REGISTRY = OrganizationSelfAuditRegistry(str(DATA_DIR / "organization_self_audits.sqlite3"))
CHIEF_AI_AUDIT_REGISTRY = ChiefAIAuditReportRegistry(str(DATA_DIR / "chief_ai_audit_reports.sqlite3"))
QUALITY_OFFICE_REGISTRY = WeeklyQualityOfficeRegistry(str(DATA_DIR / "weekly_quality_office.sqlite3"))
NIGHTLY_EXECUTIVE_REGISTRY = NightlyExecutiveReportRegistry(str(DATA_DIR / "nightly_executive_reports.sqlite3"))
TOOL_SPECIALIZATION_REGISTRY = ToolSpecializationRegistry(str(DATA_DIR / "tool_specialization.sqlite3"))
FINAL_CHAIN_REGISTRY = FinalChainEvaluationRegistry(str(DATA_DIR / "final_chain_evaluations.sqlite3"))
OUTCOME_LEDGER = OutcomeLedger(str(DATA_DIR / "outcome_ledger.sqlite3"))
INVENTION_REGISTRY = InventionRegistry(str(DATA_DIR / "inventions.sqlite3"))
INVENTION_EVALUATION_REGISTRY = InventionEvaluationRegistry(str(DATA_DIR / "invention_assessments.sqlite3"))
TOOL_EVIDENCE_REGISTRY = ToolEvidenceRegistry(str(DATA_DIR / "tool_evidence.sqlite3"))
CHIEF_DECISION_REGISTRY = ChiefDecisionRegistry(str(DATA_DIR / "chief_signal_decisions.sqlite3"))
FAMILY_MANAGER_DECISION_REGISTRY = FamilyManagerDecisionRegistry(
    str(DATA_DIR / "family_manager_signal_decisions.sqlite3")
)
EXIT_REGISTRIES = {
    family: FamilyExitPlanRegistry(str(DATA_DIR / f"exit_plans_{family.lower()}.sqlite3"), family)
    for family in FAMILIES
}
router = APIRouter(prefix="/api/research/organization", tags=["research-organization"])


def _authorize(authorization: str | None) -> None:
    token = os.getenv("IMI_API_TOKEN", "")
    environment = os.getenv("IMI_ENV", "production")
    if environment == "development" and not token:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Unauthorized")


@router.get("/manifest")
def organization_manifest(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return build_organization_manifest()


@router.get("/families/{family}/team")
def get_family_specialist_team(family: str, authorization: str | None = Header(default=None)):
    """Read-only roster of family-owned specialist roles and provider readiness."""
    _authorize(authorization)
    key = family.strip().upper()
    if key not in {*FAMILY_SPECS, "INDEPENDENT_AI"}:
        raise HTTPException(status_code=404, detail="Unknown research family")
    approved = {
        item.strip() for item in os.getenv("IMI_APPROVED_SPECIALIST_PROVIDERS", "").split(",")
        if item.strip()
    }
    try:
        return build_family_team_manifest(key, approved)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Unknown research family") from exc


@router.get("/families")
def list_organization_families(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return {"items": [
        {
            "family": "INDEPENDENT_AI", "family_id": "FAMILY-INDEPENDENT-AI-001",
            "family_type": "INDEPENDENT_AI_CANDIDATE_FAMILY",
            "scopes": [
                {"scope_id": "AI-SCOPE-SCALP-001", "horizon": "SCALP"},
                {"scope_id": "AI-SCOPE-SWING-001", "horizon": "SWING"},
                {"scope_id": "AI-SCOPE-MULTI-DAY-001", "horizon": "MULTI_DAY"},
                {"scope_id": "AI-SCOPE-TURNING-POINT-001", "horizon": "FUTURE_TURNING_POINT"},
            ],
            "manager": "INDEPENDENT-AI-FAMILY-LEAD-001", "candidate_ledger": "APPEND_ONLY",
            "decision_authority": "RESEARCH_CANDIDATE_ONLY", "risk_exit_unit": None,
            "provider_status": "NOT_CONNECTED_UNLESS_OPERATOR_APPROVED",
            "signal_emission": "DISABLED", "policy_validation": "NOT_APPLICABLE_TO_AI_CANDIDATE_FAMILY",
        },
        *[{
            "family": family,
            "manager": FAMILY_SPECS[family]["manager_id"],
            "primary_timeframe": FAMILY_SPECS[family]["primary_timeframe"],
            "analysis_mode": FAMILY_SPECS[family]["analysis_mode"],
            "risk_exit_unit": FAMILY_SPECS[family]["exit_unit_id"],
            "risk_exit_policy_version": FAMILY_SPECS[family]["exit_policy_version"],
            "policy_validation": "UNVALIDATED_RESEARCH_POLICY",
        } for family in FAMILIES]
    ]}


@router.get("/families/{family}/exit-policy")
def get_family_exit_policy(family: str, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    key = family.strip().upper()
    if key not in FAMILY_SPECS:
        raise HTTPException(status_code=404, detail="Unknown research family")
    spec = FAMILY_SPECS[key]
    return {
        "family": key,
        "unit_id": spec["exit_unit_id"],
        "policy_version": spec["exit_policy_version"],
        "policy": dict(spec["exit_policy"]),
        "validation_status": "UNVALIDATED_RESEARCH_POLICY",
        "trading": "DISABLED",
    }


@router.get("/families/{family}/exit-plans")
def list_family_exit_plans(
    family: str,
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    key = family.strip().upper()
    if key not in EXIT_REGISTRIES:
        raise HTTPException(status_code=404, detail="Unknown research family")
    try:
        return {"family": key, "items": EXIT_REGISTRIES[key].list(limit)}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Family exit-plan ledger integrity error") from exc


@router.get("/reports")
def list_family_manager_reports(
    family: str | None = None,
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        key = family.strip().upper() if family else None
        return {"items": REGISTRY.list(key, limit)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Organization report ledger integrity error") from exc


@router.get("/reports/{report_id}")
def get_family_manager_report(report_id: str, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    try:
        report = REGISTRY.get(report_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Organization report ledger integrity error") from exc
    if report is None:
        raise HTTPException(status_code=404, detail="Family-manager report not found")
    return report



@router.get("/status")
def organization_operational_status(authorization: str | None = Header(default=None)):
    """Live inventory of family activity and hard operational blockers; read-only."""
    _authorize(authorization)
    try:
        readiness = operational_readiness()
        family_status = {}
        for family in FAMILIES:
            reports = REGISTRY.list(family, limit=2000)
            exit_plans = EXIT_REGISTRIES[family].list(limit=2000)
            latest = reports[0] if reports else None
            family_status[family] = {
                "manager_id": FAMILY_SPECS[family]["manager_id"],
                "primary_timeframe": FAMILY_SPECS[family]["primary_timeframe"],
                "manager_reports_observed": len(reports),
                "manager_reports_observed_last_2000": len(reports),
                "latest_report_id": latest.get("report_id") if latest else None,
                "latest_snapshot_timestamp": (latest.get("snapshot") or {}).get("source_timestamp") if latest else None,
                "latest_manager_status": latest.get("manager_status") if latest else "NO_REPORT_YET",
                "exit_plans_observed": len(exit_plans),
                "exit_plans_observed_last_2000": len(exit_plans),
                "latest_exit_plan_id": exit_plans[0].get("plan_id") if exit_plans else None,
                "count_scope": "MOST_RECENT_2000_RECORDS_PER_FAMILY",
                "exit_policy_validation": "UNVALIDATED_RESEARCH_POLICY",
                "external_specialists": "NOT_CONNECTED",
            }
        ai_candidates = INDEPENDENT_AI_REGISTRY.list_candidates(limit=2000)
        approved_ai_providers = {
            item.strip() for item in os.getenv("IMI_APPROVED_SPECIALIST_PROVIDERS", "").split(",")
            if item.strip()
        }
        independent_ai_status = {
            "family_id": "FAMILY-INDEPENDENT-AI-001",
            "family_type": "INDEPENDENT_AI_CANDIDATE_FAMILY",
            "candidate_packets_observed_last_2000": len(ai_candidates),
            "latest_candidate_id": ai_candidates[0].get("candidate_id") if ai_candidates else None,
            "provider_status": "ALLOWLIST_CONFIGURED_CONNECTION_UNVERIFIED" if approved_ai_providers else "NOT_CONNECTED",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
            "scientific_certification": "SEPARATE_INDEPENDENT_FINAL_CHAIN_REQUIRED",
        }
        audits = SELF_AUDIT_REGISTRY.list(limit=1)
        total_reports = sum(item.get("manager_reports_observed", 0) for item in family_status.values())
        return {
            "organization_id": "IMI-FIVE-FAMILY-ORGANIZATION-001",
            "organizational_family_count": 5,
            "organization_state": "SHADOW_RESEARCH_ONLY",
            "operational_state": (
                "BLOCKED_NO_APPROVED_LIVE_DATA_CONFIGURATION"
                if not readiness["configured"]["generic_market_data_adapter_configured"]
                else "SHADOW_RESEARCH_CONFIGURED_NOT_SCIENTIFICALLY_VALIDATED"
            ),
            "families": family_status,
            "independent_ai_family": independent_ai_status,
            "family_reports_observed_last_2000_per_family": total_reports,
            "exit_plans_observed_last_2000_per_family": sum(
                item["exit_plans_observed_last_2000"] for item in family_status.values()
            ),
            "status_count_limit_per_family": 2000,
            "latest_self_audit_id": audits[0].get("audit_id") if audits else None,
            "readiness": readiness,
            "execution": {
                "signal_emission": "DISABLED",
                "broker_and_order_routing": "DISABLED",
                "automatic_promotion": "FORBIDDEN",
            },
            "status_is_diagnostic_only": True,
        }
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(status_code=500, detail="Organization status inventory failed closed") from exc


@router.post("/self-audits/run")
def run_organization_self_audit(
    family: str | None = None,
    limit: int = Query(default=500, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    """Audit stored family reports; no caller-supplied quality booleans are accepted."""
    _authorize(authorization)
    key = family.strip().upper() if family else None
    if key is not None and key not in FAMILIES:
        raise HTTPException(status_code=422, detail="Unknown research family")
    try:
        reports = REGISTRY.list(key, limit)
        receipts = []
        for report in reports:
            receipt = audit_family_report(report)
            stored = SELF_AUDIT_REGISTRY.append(receipt)
            receipts.append({**receipt, **stored})
        return {
            "audit_version": "IMI-ORG-SELF-AUDIT-001@1.0.0",
            "audited_reports": len(receipts),
            "items": receipts,
            "predictive_accuracy_assessed": False,
            "scientific_validity_claimed": False,
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Organization self-audit failed closed") from exc


@router.get("/self-audits")
def list_organization_self_audits(
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        return {"items": SELF_AUDIT_REGISTRY.list(limit)}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Organization self-audit ledger integrity error") from exc


@router.post("/quality-office/weekly/run")
def run_weekly_quality_office(limit: int = Query(default=2000, ge=1, le=2000), authorization: str | None = Header(default=None)):
    """Create an append-only weekly process-quality review for the owner and Chief."""
    _authorize(authorization)
    try:
        reports = REGISTRY.list(None, limit)
        receipts = []
        for report in reports:
            receipt = audit_family_report(report)
            SELF_AUDIT_REGISTRY.append(receipt)
            receipts.append(receipt)
        weekly = build_weekly_quality_report(reports, receipts)
        stored = QUALITY_OFFICE_REGISTRY.append(weekly)
        return {**weekly, **stored}
    except (ValueError, RuntimeError, OSError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=500, detail="Weekly quality office failed closed") from exc


@router.get("/nightly-reports")
def list_nightly_executive_reports(limit: int = Query(default=100, ge=1, le=2000), authorization: str | None = Header(default=None)):
    """Read immutable nightly reports escalated to the Chief and project owner."""
    _authorize(authorization)
    try:
        return {"items": NIGHTLY_EXECUTIVE_REGISTRY.list(limit)}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Nightly executive ledger integrity error") from exc


@router.get("/quality-office/weekly")
def list_weekly_quality_office(limit: int = Query(default=52, ge=1, le=200), authorization: str | None = Header(default=None)):
    """Return stored weekly quality reports for the Chief and project owner."""
    _authorize(authorization)
    try:
        return {"items": QUALITY_OFFICE_REGISTRY.list(limit)}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Weekly quality office ledger integrity error") from exc


def _load_rule_candidate_packet(signal_id: str, origin_family: str) -> dict:
    """Resolve legacy active-ledger records or verified live cards from signals.sqlite3."""
    import json
    import sqlite3

    family = str(origin_family).strip().upper()
    if family not in FAMILIES:
        raise HTTPException(status_code=422, detail="Unknown Chief review origin family")

    legacy_db = DATA_DIR / "active_signal_ledger.sqlite3"
    if legacy_db.exists():
        try:
            with sqlite3.connect(legacy_db) as db:
                row = db.execute(
                    "SELECT family,payload FROM signals WHERE signal_id=?",
                    (signal_id,),
                ).fetchone()
        except sqlite3.Error:
            row = None
        if row is not None:
            if str(row[0]).strip().upper() != family:
                raise HTTPException(status_code=409, detail="Candidate family does not match stored record")
            try:
                packet = json.loads(row[1])
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=503, detail="Candidate payload failed integrity parsing") from exc
            if packet.get("signal_id") != signal_id or str(packet.get("family", "")).upper() != family:
                raise HTTPException(status_code=503, detail="Candidate identity binding failed")
            snapshot_id = packet.get("snapshot_id")
            if not snapshot_id:
                raise HTTPException(status_code=503, detail="Candidate snapshot identity is missing")
            stored_checksum = packet.get("snapshot_sha256")
            if stored_checksum:
                if not isinstance(stored_checksum, str) or len(stored_checksum) != 64 or any(
                    char not in "0123456789abcdefABCDEF" for char in stored_checksum
                ):
                    raise HTTPException(status_code=503, detail="Candidate snapshot checksum is malformed")
                # Legacy append-only candidate packets already bind the immutable
                # checksum. Preserve their existing resolution contract.
                packet["snapshot_sha256"] = stored_checksum.lower()
                return packet
            snapshot = SNAPSHOT_REGISTRY.get(snapshot_id)
            if snapshot is None:
                raise HTTPException(status_code=404, detail="Candidate source snapshot is unavailable")
            checksum = snapshot.get("checksum_sha256")
            if not checksum:
                raise HTTPException(status_code=503, detail="Candidate snapshot checksum binding failed")
            packet["snapshot_sha256"] = checksum
            return packet

    record = SIGNAL_STORE.get(signal_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Signal candidate does not exist in the verified signal store")
    if str(record.get("family", "")).strip().upper() != family:
        raise HTTPException(status_code=409, detail="Chief review origin family does not match stored candidate")
    snapshot_id = record.get("snapshot_id")
    if not snapshot_id:
        raise HTTPException(status_code=503, detail="Signal candidate has no verified source snapshot")
    snapshot = SNAPSHOT_REGISTRY.get(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Signal candidate source snapshot is unavailable")
    if (
        str(snapshot.get("symbol", "")).upper() != str(record.get("symbol", "")).upper()
        or str(snapshot.get("timeframe", "")).upper() != str(record.get("horizon", "")).upper()
        or snapshot.get("source") != record.get("source")
        or snapshot.get("source_timestamp") != record.get("source_timestamp")
    ):
        raise HTTPException(status_code=503, detail="Signal candidate does not match its verified source snapshot")

    checksum = snapshot.get("checksum_sha256")
    if not checksum:
        raise HTTPException(status_code=503, detail="Verified source snapshot has no checksum")
    return {
        "signal_id": record["id"],
        "family": family,
        "symbol": record["symbol"],
        "direction": record["direction"],
        "timeframe": record["horizon"],
        "horizon": record["horizon"],
        "snapshot_id": snapshot_id,
        "snapshot_sha256": checksum,
        "source": record.get("source"),
        "source_timestamp": record.get("source_timestamp"),
        "reference_price": record.get("reference_price"),
        "entry_low": record.get("entry_low"),
        "entry_high": record.get("entry_high"),
        "stop_loss": record.get("stop_loss"),
        "take_profits": record.get("targets", []),
        "probability": record.get("probability"),
        "data_status": record.get("data_status"),
        "status": record.get("status"),
        "rationale": record.get("rationale"),
        "tool_id": record.get("tool_id"),
        "created_at": record.get("created_at"),
        "evidence_refs": [snapshot_id, checksum],
        "decision_authority": "RESEARCH_CANDIDATE_ONLY",
        "scientific_status": "UNVALIDATED_RESEARCH",
        "promotion": "FORBIDDEN",
        "broker_execution": "DISABLED",
        "trading": "DISABLED",
    }


def _list_rule_candidate_packets(family: str, limit: int) -> list[dict]:
    """Merge legacy candidate packets with verified live-data signal cards."""
    import json
    import sqlite3

    key = str(family).strip().upper()
    signal_ids: list[str] = []
    seen: set[str] = set()
    legacy_db = DATA_DIR / "active_signal_ledger.sqlite3"
    if legacy_db.exists():
        try:
            with sqlite3.connect(legacy_db) as db:
                rows = db.execute(
                    "SELECT signal_id FROM signals WHERE family=? ORDER BY created_at DESC LIMIT ?",
                    (key, limit),
                ).fetchall()
            for row in rows:
                signal_id = str(row[0])
                if signal_id and signal_id not in seen:
                    seen.add(signal_id)
                    signal_ids.append(signal_id)
        except sqlite3.Error:
            pass
    for record in SIGNAL_STORE.list(key, limit):
        signal_id = str(record.get("id", ""))
        if signal_id and signal_id not in seen:
            seen.add(signal_id)
            signal_ids.append(signal_id)
    packets = []
    for signal_id in signal_ids[:limit]:
        try:
            packets.append(_load_rule_candidate_packet(signal_id, key))
        except HTTPException:
            continue
    return packets


def _resolve_chief_candidate(signal_id: str, origin_family: str) -> dict:
    """Resolve the actual immutable candidate before Chief review; reject invented IDs."""
    family = origin_family.strip().upper()
    if family == "AI":
        candidate = INDEPENDENT_AI_REGISTRY.get_candidate(signal_id)
        if candidate is None:
            raise HTTPException(status_code=404, detail="AI candidate does not exist in the independent-AI ledger")
        packet = candidate.get("candidate") or {}
        return {
            "signal_id": signal_id, "origin_family": "AI",
            "snapshot_id": packet.get("snapshot_id"),
            "snapshot_sha256": packet.get("snapshot_sha256"),
            "candidate_sha256": candidate.get("candidate_sha256"),
            "symbol": packet.get("symbol"), "direction": packet.get("direction"),
            "horizon": packet.get("horizon"), "status": candidate.get("review_status"),
        }
    packet = _load_rule_candidate_packet(signal_id, family)
    return {
        "signal_id": signal_id, "origin_family": family,
        "snapshot_id": packet.get("snapshot_id"),
        "snapshot_sha256": packet.get("snapshot_sha256"),
        "symbol": packet.get("symbol"), "direction": packet.get("direction"),
        "horizon": packet.get("timeframe") or packet.get("horizon"),
        "status": packet.get("status"),
    }


@router.get("/families/{family}/candidates")
def list_family_manager_candidates(
    family: str,
    limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
):
    """List only stored candidates for a family, with their latest manager sign-off."""
    _authorize(authorization)
    key = family.strip().upper()
    if key not in FAMILY_SPECS:
        raise HTTPException(status_code=404, detail="Unknown research family")
    items = []
    for candidate in _list_rule_candidate_packets(key, limit):
        latest = FAMILY_MANAGER_DECISION_REGISTRY.latest_for_signal(candidate.get("signal_id", ""))
        items.append({
            "candidate": candidate,
            "manager_decision": latest,
            "manager_state": (
                "FAMILY_MANAGER_APPROVED" if latest and latest.get("decision") == "APPROVE"
                else "FAMILY_MANAGER_REJECTED" if latest and latest.get("decision") == "REJECT"
                else "MANAGER_REVIEW_REQUIRED"
            ),
            "manager_role_id": FAMILY_SPECS[key]["manager_id"],
        })
    return {
        "family": key, "manager_role_id": FAMILY_SPECS[key]["manager_id"],
        "items": items, "count": len(items),
        "decision_authority": "AUTHENTICATED_OPERATOR_SIGNOFF_FOR_NAMED_FAMILY_MANAGER_ROLE",
        "identity_note": "A distinct human identity is not asserted unless separately configured.",
    }


@router.post("/families/{family}/decisions")
def append_family_manager_decision(
    family: str,
    body: dict,
    authorization: str | None = Header(default=None),
):
    """Record family-manager approval/rejection on a specific, existing candidate."""
    _authorize(authorization)
    key = family.strip().upper()
    if key not in FAMILY_SPECS:
        raise HTTPException(status_code=404, detail="Unknown research family")
    signal_id = body.get("signal_id", "")
    resolved = _resolve_chief_candidate(signal_id, key)
    evidence_refs = body.get("evidence_refs", [])
    if not isinstance(evidence_refs, list):
        raise HTTPException(status_code=422, detail="evidence_refs must be a list of immutable evidence IDs")
    required_refs = {resolved.get("snapshot_id"), resolved.get("snapshot_sha256")}
    required_refs.discard(None)
    supplied_refs = {item.strip() for item in evidence_refs if isinstance(item, str) and item.strip()}
    if not required_refs or not required_refs.issubset(supplied_refs):
        raise HTTPException(
            status_code=422,
            detail="Family-manager review must include the candidate's verified snapshot ID and checksum",
        )
    try:
        decision = FAMILY_MANAGER_DECISION_REGISTRY.append(
            signal_id=signal_id,
            family=key,
            manager_role_id=FAMILY_SPECS[key]["manager_id"],
            decision=body.get("decision", ""),
            rationale=body.get("rationale", ""),
            evidence_refs=evidence_refs,
            snapshot_id=resolved["snapshot_id"],
            snapshot_sha256=resolved["snapshot_sha256"],
        )
        return {
            **decision, "candidate": resolved, "candidate_verified": True,
            "next_step": (
                "CHIEF_REVIEW_REQUIRED" if decision["decision"] == "APPROVE"
                else "FAMILY_MANAGER_FOLLOW_UP_REQUIRED"
            ),
        }
    except (ValueError, RuntimeError, OSError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Family-manager sign-off requires valid candidate-bound evidence and rationale",
        ) from exc


@router.post("/chief/decisions")
def append_chief_signal_decision(body: dict, authorization: str | None = Header(default=None)):
    """Record Chief review only after resolving a real candidate and its source evidence."""
    _authorize(authorization)
    signal_id = body.get("signal_id", "")
    origin_family = body.get("origin_family", "")
    resolved = _resolve_chief_candidate(signal_id, origin_family)
    evidence_refs = body.get("evidence_refs", [])
    if not isinstance(evidence_refs, list):
        raise HTTPException(status_code=422, detail="evidence_refs must be a list of immutable evidence IDs")
    required_refs = {resolved.get("snapshot_id"), resolved.get("snapshot_sha256")}
    if resolved.get("candidate_sha256"):
        required_refs.add(resolved["candidate_sha256"])
    required_refs.discard(None)
    supplied_refs = {item.strip() for item in evidence_refs if isinstance(item, str) and item.strip()}
    manager_decision = None
    if str(origin_family).strip().upper() != "AI":
        manager_decision = FAMILY_MANAGER_DECISION_REGISTRY.latest_for_signal(signal_id)
        expected_family = str(origin_family).strip().upper()
        expected_manager = FAMILY_SPECS.get(expected_family, {}).get("manager_id")
        if (
            not manager_decision
            or manager_decision.get("decision") != "APPROVE"
            or manager_decision.get("family") != expected_family
            or manager_decision.get("manager_role_id") != expected_manager
            or manager_decision.get("snapshot_id") != resolved.get("snapshot_id")
            or manager_decision.get("snapshot_sha256") != resolved.get("snapshot_sha256")
        ):
            raise HTTPException(
                status_code=409,
                detail="Four-family candidates require candidate-specific FAMILY_MANAGER_APPROVE before Chief review; AI candidates route directly to Chief.",
            )
        required_refs.update({
            manager_decision["decision_id"], manager_decision["payload_sha256"],
        })
    if not required_refs or not required_refs.issubset(supplied_refs):
        raise HTTPException(status_code=422, detail="Chief evidence must include the candidate's verified snapshot ID and checksum; AI review must also include candidate checksum")
    try:
        decision = CHIEF_DECISION_REGISTRY.append(
            signal_id=signal_id, origin_family=origin_family,
            decision=body.get("decision", ""), rationale=body.get("rationale", ""),
            evidence_refs=evidence_refs,
        )
        return {**decision, "candidate": resolved, "candidate_verified": True,
                "family_manager_decision": manager_decision,
                "organization_output": "DISABLED_RESEARCH_ONLY",
                "signal_emission": "DISABLED", "broker_execution": "DISABLED"}
    except (ValueError, RuntimeError, OSError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Chief decision requires valid signal identity, candidate-bound evidence and rationale") from exc


@router.get("/chief/decisions")
def list_chief_signal_decisions(
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        return {"items": CHIEF_DECISION_REGISTRY.list(limit)}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Chief decision ledger integrity error") from exc


@router.get("/chief/approved-output")
def chief_approved_research_output(
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    """Expose only Chief-approved, evidence-bound candidates as organization research output."""
    _authorize(authorization)
    import json
    import sqlite3

    approved = []
    seen = set()
    for decision in CHIEF_DECISION_REGISTRY.list(limit=min(limit * 4, 2000)):
        signal_id = decision["signal_id"]
        if signal_id in seen:
            continue
        seen.add(signal_id)
        if decision["decision"] != "APPROVE":
            continue
        try:
            candidate = _resolve_chief_candidate(signal_id, decision["origin_family"])
            required_refs = {candidate.get("snapshot_id"), candidate.get("snapshot_sha256")}
            if candidate.get("candidate_sha256"):
                required_refs.add(candidate["candidate_sha256"])
            manager_decision = None
            if decision["origin_family"] != "AI":
                manager_decision = FAMILY_MANAGER_DECISION_REGISTRY.latest_for_signal(signal_id)
                if (
                    not manager_decision
                    or manager_decision.get("decision") != "APPROVE"
                    or manager_decision.get("family") != decision["origin_family"]
                    or manager_decision.get("snapshot_id") != candidate.get("snapshot_id")
                    or manager_decision.get("snapshot_sha256") != candidate.get("snapshot_sha256")
                ):
                    continue
                required_refs.update({
                    manager_decision["decision_id"], manager_decision["payload_sha256"],
                })
            if not required_refs.issubset(set(decision["evidence_refs"])):
                continue
            if decision["origin_family"] == "AI":
                packet = (INDEPENDENT_AI_REGISTRY.get_candidate(signal_id) or {}).get("candidate")
                if not packet:
                    continue
                packet = {**packet, "signal_id": signal_id, "signal_index": "AI"}
            else:
                packet = _load_rule_candidate_packet(signal_id, decision["origin_family"])
            approved.append({
                "signal_id": signal_id, "origin_family": decision["origin_family"],
                "decision_id": decision["decision_id"], "chief_decision": "APPROVE",
                "chief_decided_at": decision["decided_at"], "rationale": decision["rationale"],
                "evidence_refs": decision["evidence_refs"], "candidate": packet,
                "family_manager_decision": manager_decision,
                "organization_output": "CHIEF_APPROVED_RESEARCH_SIGNAL",
                "signal_emission": "RESEARCH_APP_OUTPUT_ONLY",
                "broker_execution": "DISABLED", "live_trading": "DISABLED",
            })
            if len(approved) >= limit:
                break
        except (HTTPException, RuntimeError, OSError, sqlite3.Error, TypeError, ValueError):
            continue
    return {"items": approved, "count": len(approved),
            "approval_authority": "CHIEF_DECISION_ENGINEER",
            "output_scope": "APP_RESEARCH_SIGNAL_CARDS_ONLY",
            "signal_emission": "RESEARCH_APP_OUTPUT_ONLY",
            "broker_execution": "DISABLED", "live_trading": "DISABLED"}


@router.post("/chief/ai-audit-reports")
def append_chief_ai_audit_report(body: dict, authorization: str | None = Header(default=None)):
    """Append a read-only AI system-audit receipt for Chief review; never a signal decision."""
    _authorize(authorization)
    try:
        receipt = CHIEF_AI_AUDIT_REGISTRY.append(body)
        return {
            **receipt,
            "recipient": "CHIEF-DECISION-ENGINEER-001",
            "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX_PENDING_REVIEW",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Chief AI audit ledger integrity error") from exc


@router.get("/chief/ai-audit-reports")
def list_chief_ai_audit_reports(
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        return {
            "items": CHIEF_AI_AUDIT_REGISTRY.list(limit),
            "recipient": "CHIEF-DECISION-ENGINEER-001",
            "review_status": "PENDING_CHIEF_REVIEW",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Chief AI audit ledger integrity error") from exc


@router.get("/chief/inbox")
def chief_decision_inbox(
    limit: int = Query(default=200, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    """Unified read-only inbox: family reports, independent audits and weekly quality findings."""
    _authorize(authorization)
    try:
        events = []
        registry_limit = min(limit, 500)
        for report in REGISTRY.list(None, registry_limit):
            events.append({
                "event_type": "FAMILY_MANAGER_REPORT",
                "event_id": report.get("report_id"),
                "recorded_at": report.get("recorded_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": report.get("family"),
                "priority": "HIGH" if report.get("manager_status") not in {"REVIEW_COMPLETE"} else "NORMAL",
                "summary": {
                    "manager_status": report.get("manager_status"),
                    "manager_recommendation": report.get("manager_recommendation"),
                    "candidate": report.get("candidate"),
                    "scanner_review": report.get("scanner_review"),
                    "tool_recommendations": report.get("tool_recommendations", []),
                    "invention_feedback": report.get("invention_feedback", []),
                    "research_needs": report.get("research_needs", []),
                    "specialist_dissent": report.get("specialist_dissent", []),
                    "risk_exit_review": report.get("risk_exit_review"),
                    "gate_result": report.get("gate_result"),
                },
                "source_ref": report.get("report_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for audit in SELF_AUDIT_REGISTRY.list(limit):
            events.append({
                "event_type": "INDEPENDENT_ORGANIZATION_AUDIT",
                "event_id": audit.get("audit_id"),
                "recorded_at": audit.get("recorded_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": audit.get("family"),
                "priority": "HIGH" if audit.get("status") == "NOT_READY_BLOCKING_FINDINGS" else "NORMAL",
                "summary": audit,
                "source_ref": audit.get("audit_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for nightly in NIGHTLY_EXECUTIVE_REGISTRY.list(limit):
            failed = nightly.get("failed_stages") or []
            skipped = nightly.get("skipped_stages") or []
            events.append({
                "event_type": "NIGHTLY_EXECUTIVE_AUDIT_REPORT",
                "event_id": nightly.get("executive_ledger_receipt", {}).get("report_id") or nightly.get("run_id"),
                "recorded_at": nightly.get("finished_at") or nightly.get("started_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": None,
                "priority": "HIGH" if failed else "NORMAL" if not skipped else "REVIEW",
                "summary": nightly,
                "source_ref": nightly.get("run_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for quality in QUALITY_OFFICE_REGISTRY.list(limit):
            events.append({
                "event_type": "WEEKLY_QUALITY_OFFICE_REVIEW",
                "event_id": quality.get("report_id"),
                "recorded_at": quality.get("generated_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": None,
                "priority": "HIGH" if (quality.get("management_summary") or {}).get("families_requiring_correction", 0) else "NORMAL",
                "summary": quality,
                "source_ref": quality.get("report_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for evidence in TOOL_SPECIALIZATION_REGISTRY.list_evidence(limit=registry_limit):
            payload = evidence.get("evidence") or {}
            events.append({
                "event_type": "TOOL_OOS_SPECIALIZATION_EVIDENCE",
                "event_id": evidence.get("evidence_id"),
                "recorded_at": evidence.get("recorded_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": (payload.get("context") or {}).get("family"),
                "priority": "HIGH" if payload.get("independent_review_passed") is not True else "NORMAL",
                "summary": evidence,
                "source_ref": evidence.get("evidence_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for evidence in TOOL_EVIDENCE_REGISTRY.list(limit=registry_limit):
            payload = evidence.get("evidence") or {}
            events.append({
                "event_type": "SEGMENTED_TOOL_PERFORMANCE_EVIDENCE",
                "event_id": evidence.get("evidence_id"),
                "recorded_at": evidence.get("recorded_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": payload.get("family"),
                "priority": "HIGH" if payload.get("source_trust") != "VENDOR_AUTHENTICATED" else "NORMAL",
                "summary": evidence,
                "source_ref": evidence.get("evidence_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for invention in INVENTION_REGISTRY.list(limit=registry_limit):
            invention_id = invention.get("invention_id")
            events.append({
                "event_type": "INVENTION_REGISTERED",
                "event_id": invention_id,
                "recorded_at": invention.get("created_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": invention.get("family"),
                "priority": "NORMAL",
                "summary": invention,
                "source_ref": invention_id,
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
            for assessment in INVENTION_EVALUATION_REGISTRY.list(invention_id, limit=registry_limit):
                result = assessment.get("assessment") or {}
                events.append({
                    "event_type": "INVENTION_INDEPENDENT_ASSESSMENT",
                    "event_id": assessment.get("assessment_id"),
                    "recorded_at": assessment.get("assessed_at"),
                    "recipient": "CHIEF-DECISION-ENGINEER-001",
                    "family": invention.get("family"),
                    "priority": "HIGH" if result.get("verdict") in {"REJECT", "FAIL"} else "NORMAL",
                    "summary": assessment,
                    "source_ref": assessment.get("assessment_id"),
                    "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
                })
        for evaluation in FINAL_CHAIN_REGISTRY.list(limit=registry_limit):
            result = evaluation.get("evaluation") or {}
            events.append({
                "event_type": "FINAL_SCIENTIFIC_CHAIN_EVALUATION",
                "event_id": evaluation.get("evaluation_id"),
                "recorded_at": evaluation.get("created_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": None,
                "priority": "HIGH" if result.get("overall_status") != "PASS" else "NORMAL",
                "summary": evaluation,
                "source_ref": evaluation.get("evaluation_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for outcome in OUTCOME_LEDGER.list(limit=registry_limit):
            events.append({
                "event_type": "CANDIDATE_OR_OUTCOME_LEDGER_EVENT",
                "event_id": outcome.get("event_id"),
                "recorded_at": outcome.get("created_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": (outcome.get("payload") or {}).get("family"),
                "priority": "NORMAL",
                "summary": outcome,
                "source_ref": outcome.get("candidate_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX",
            })
        for manager_decision in FAMILY_MANAGER_DECISION_REGISTRY.list(limit=registry_limit):
            if manager_decision.get("decision") != "APPROVE":
                continue
            events.append({
                "event_type": "FAMILY_MANAGER_APPROVED_SIGNAL_CANDIDATE",
                "event_id": manager_decision.get("decision_id"),
                "recorded_at": manager_decision.get("decided_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": manager_decision.get("family"),
                "priority": "HIGH",
                "summary": manager_decision,
                "source_ref": manager_decision.get("signal_id"),
                "delivery": "READY_FOR_CHIEF_REVIEW_AFTER_FAMILY_MANAGER_SIGNOFF",
            })
        for ai_candidate in INDEPENDENT_AI_REGISTRY.list_candidates(limit=registry_limit):
            packet = ai_candidate.get("candidate") or {}
            events.append({
                "event_type": "INDEPENDENT_AI_SIGNAL_CANDIDATE",
                "event_id": ai_candidate.get("candidate_id"),
                "recorded_at": ai_candidate.get("created_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": packet.get("horizon"),
                "signal_index": "AI",
                "priority": "HIGH",
                "summary": {
                    "candidate_id": ai_candidate.get("candidate_id"),
                    "symbol": packet.get("symbol"),
                    "direction": packet.get("direction"),
                    "horizon": packet.get("horizon"),
                    "thesis": packet.get("thesis"),
                    "snapshot_id": packet.get("snapshot_id"),
                    "snapshot_sha256": packet.get("snapshot_sha256"),
                    "candidate_sha256": ai_candidate.get("candidate_sha256"),
                    "review_status": ai_candidate.get("review_status"),
                    "origin_index": "AI",
                    "direct_to_chief": True,
                },
                "source_ref": ai_candidate.get("candidate_id"),
                "delivery": "DIRECT_TO_CHIEF_AUTHENTICATED_INBOX_PENDING_REVIEW",
            })
        for audit_report in CHIEF_AI_AUDIT_REGISTRY.list(limit):
            counts = audit_report.get("severity_counts") or {}
            high_priority = int(counts.get("CRITICAL", 0) or 0) + int(counts.get("HIGH", 0) or 0)
            events.append({
                "event_type": "AI_SYSTEM_AUDIT_REPORT",
                "event_id": audit_report.get("report_id"),
                "recorded_at": audit_report.get("recorded_at"),
                "recipient": "CHIEF-DECISION-ENGINEER-001",
                "family": "AI" if audit_report.get("source") == "QWEN_OLLAMA" else "AI_TWO",
                "priority": "HIGH" if high_priority else "REVIEW",
                "summary": {
                    "report_id": audit_report.get("report_id"),
                    "source": audit_report.get("source"),
                    "model": audit_report.get("model"),
                    "runtime": audit_report.get("runtime"),
                    "status": audit_report.get("status"),
                    "audited_commit": audit_report.get("audited_commit"),
                    "report_sha256": audit_report.get("report_sha256"),
                    "report_ref": audit_report.get("report_ref"),
                    "audit_summary": audit_report.get("summary"),
                    "severity_counts": counts,
                    "severity_counts_status": audit_report.get("severity_counts_status"),
                    "review_status": audit_report.get("review_status"),
                    "chief_review_required": True,
                    "signal_emission": "DISABLED",
                    "trading": "DISABLED",
                },
                "source_ref": audit_report.get("report_id"),
                "delivery": "AVAILABLE_IN_AUTHENTICATED_CHIEF_INBOX_PENDING_REVIEW",
            })
        events.sort(key=lambda item: item.get("recorded_at") or "", reverse=True)
        return {
            "inbox_id": "IMI-CHIEF-INBOX-001",
            "recipient": "CHIEF-DECISION-ENGINEER-001",
            "also_visible_to": "PROJECT_OWNER",
            "items": events[:limit],
            "total_observed_before_limit": len(events),
            "event_types": [
                "FAMILY_MANAGER_REPORT",
                "FAMILY_MANAGER_APPROVED_SIGNAL_CANDIDATE",
                "INDEPENDENT_ORGANIZATION_AUDIT",
                "WEEKLY_QUALITY_OFFICE_REVIEW",
                "NIGHTLY_EXECUTIVE_AUDIT_REPORT",
                "TOOL_OOS_SPECIALIZATION_EVIDENCE",
                "SEGMENTED_TOOL_PERFORMANCE_EVIDENCE",
                "INVENTION_REGISTERED",
                "INVENTION_INDEPENDENT_ASSESSMENT",
                "FINAL_SCIENTIFIC_CHAIN_EVALUATION",
                "CANDIDATE_OR_OUTCOME_LEDGER_EVENT",
                "AI_SYSTEM_AUDIT_REPORT",
            ],
            "delivery_semantics": "AUTHENTICATED_PULL_INBOX_NOT_PUSH_EMAIL_OR_CHAT",
            "read_state": "NOT_TRACKED",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }
    except (ValueError, RuntimeError, OSError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(status_code=500, detail="Chief decision inbox failed closed") from exc
