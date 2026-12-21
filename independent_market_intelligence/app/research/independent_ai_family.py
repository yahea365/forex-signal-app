"""Isolated fifth-family AI candidate ledger and chief shadow-review workflow.

This module accepts evidence-only candidate packets from an explicitly allowlisted
provider identity. It does not call providers, certify science, emit signals, or trade.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Query
from app.data.snapshot_registry import SnapshotRegistry
from pydantic import BaseModel, Field, ConfigDict

BASE = Path(__file__).resolve().parents[2]
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SCOPES = {
    "AI-SCOPE-SCALP-001": "SCALP",
    "AI-SCOPE-SWING-001": "SWING",
    "AI-SCOPE-MULTI-DAY-001": "MULTI_DAY",
    "AI-SCOPE-TURNING-POINT-001": "FUTURE_TURNING_POINT",
}
_VERDICTS = {
    "ACCEPT_SHADOW", "REJECT", "RETURN_FOR_REVISION",
    "HOLD_INSUFFICIENT_EVIDENCE", "CONFLICT_REVIEW", "ABSTAIN",
}


def _canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha(value: dict) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _aware(value: str, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _nonempty_text(value, field: str, max_length: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ValueError(f"{field} must be non-empty text of at most {max_length} characters")
    return value.strip()


def validate_candidate(payload: dict, approved_providers: set[str]) -> dict:
    required = {
        "contract_version", "scope_id", "symbol", "direction", "horizon",
        "as_of", "expires_at", "snapshot_id", "snapshot_sha256",
        "data_lineage", "model", "thesis", "evidence", "counter_evidence",
        "entry_hypothesis", "invalidation", "target_hypotheses", "costs",
        "uncertainty", "dependency_disclosure",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError("candidate packet must match the exact independent-AI contract")
    if payload["contract_version"] != "imi-independent-ai-candidate-v1":
        raise ValueError("unsupported independent-AI candidate contract")
    scope = payload["scope_id"]
    if scope not in _SCOPES:
        raise ValueError("unknown independent-AI scope")
    if payload["horizon"] != _SCOPES[scope]:
        raise ValueError("horizon does not match the declared AI scope")
    symbol = _nonempty_text(payload["symbol"], "symbol", 32).upper()
    if not re.fullmatch(r"[A-Z0-9._-]{3,32}", symbol):
        raise ValueError("symbol contains unsupported characters")
    if payload["direction"] not in {"BUY", "SELL", "NEUTRAL"}:
        raise ValueError("direction must be BUY, SELL, or NEUTRAL")
    as_of = _aware(payload["as_of"], "as_of")
    expires = _aware(payload["expires_at"], "expires_at")
    if expires <= as_of:
        raise ValueError("expires_at must be later than as_of")
    if not isinstance(payload["snapshot_id"], str) or not payload["snapshot_id"].strip():
        raise ValueError("snapshot_id is required")
    if not isinstance(payload["snapshot_sha256"], str) or not _SHA256.fullmatch(payload["snapshot_sha256"]):
        raise ValueError("snapshot_sha256 must be lowercase SHA-256")
    lineage = payload["data_lineage"]
    if not isinstance(lineage, list) or not lineage or any(not isinstance(x, dict) for x in lineage):
        raise ValueError("data_lineage must contain at least one structured lineage item")
    model = payload["model"]
    if not isinstance(model, dict) or set(model) != {"provider_id", "model_id", "model_version", "prompt_sha256"}:
        raise ValueError("model metadata must include provider, model, version and prompt digest")
    for key in ("provider_id", "model_id", "model_version"):
        _nonempty_text(model[key], f"model.{key}", 200)
    if model["provider_id"] not in approved_providers:
        raise PermissionError("model provider is not operator-approved")
    if not isinstance(model["prompt_sha256"], str) or not _SHA256.fullmatch(model["prompt_sha256"]):
        raise ValueError("model.prompt_sha256 must be lowercase SHA-256")
    _nonempty_text(payload["thesis"], "thesis")
    for field in ("evidence", "counter_evidence", "target_hypotheses"):
        if not isinstance(payload[field], list):
            raise ValueError(f"{field} must be a list")
    if not payload["evidence"] or any(not isinstance(x, dict) for x in payload["evidence"]):
        raise ValueError("at least one structured evidence item is required")
    if any(not isinstance(x, dict) for x in payload["counter_evidence"]):
        raise ValueError("counter_evidence items must be structured objects")
    if not payload["target_hypotheses"] or any(not isinstance(x, dict) for x in payload["target_hypotheses"]):
        raise ValueError("at least one structured target hypothesis is required")
    for field in ("entry_hypothesis", "invalidation", "costs", "uncertainty", "dependency_disclosure"):
        if not isinstance(payload[field], dict) or not payload[field]:
            raise ValueError(f"{field} must be a non-empty object")
    costs = payload["costs"]
    if set(costs) != {"spread", "commission", "slippage", "swap", "currency"}:
        raise ValueError("costs must disclose spread, commission, slippage, swap and currency")
    for key in ("spread", "commission", "slippage", "swap"):
        value = costs[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"costs.{key} must be a non-negative number")
    _nonempty_text(costs["currency"], "costs.currency", 12)
    uncertainty = payload["uncertainty"]
    if set(uncertainty) != {"status", "estimate", "calibration_receipt"}:
        raise ValueError("uncertainty must declare status, estimate and calibration_receipt")
    if uncertainty["status"] == "UNCALIBRATED":
        if uncertainty["estimate"] is not None or uncertainty["calibration_receipt"] is not None:
            raise ValueError("uncalibrated candidates cannot claim a numeric uncertainty estimate")
    elif uncertainty["status"] == "CALIBRATED":
        if not isinstance(uncertainty["calibration_receipt"], str) or not uncertainty["calibration_receipt"].strip():
            raise ValueError("calibrated uncertainty requires a calibration receipt reference")
        if not isinstance(uncertainty["estimate"], (int, float)) or isinstance(uncertainty["estimate"], bool):
            raise ValueError("calibrated uncertainty estimate must be numeric")
    else:
        raise ValueError("uncertainty status must be UNCALIBRATED or CALIBRATED")
    _nonempty_text(payload["dependency_disclosure"].get("shared_snapshot_status"), "dependency_disclosure.shared_snapshot_status", 200)
    _nonempty_text(payload["dependency_disclosure"].get("independence_claim"), "dependency_disclosure.independence_claim", 1000)
    normalized = dict(payload)
    normalized["symbol"] = symbol
    normalized["direction"] = payload["direction"]
    return normalized


class CandidateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate: dict


class ChiefReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: str
    reviewer_id: str = Field(min_length=1, max_length=128)
    rationale: str = Field(min_length=8, max_length=4000)


class IndependentAIFamilyRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ai_candidates (
                candidate_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                candidate_sha256 TEXT NOT NULL UNIQUE, candidate_json TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS ai_candidates_no_update
                BEFORE UPDATE ON ai_candidates
                BEGIN SELECT RAISE(ABORT, 'independent-AI candidate ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS ai_candidates_no_delete
                BEFORE DELETE ON ai_candidates
                BEGIN SELECT RAISE(ABORT, 'independent-AI candidate ledger is append-only'); END""")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_chief_reviews (
                review_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL,
                created_at TEXT NOT NULL, verdict TEXT NOT NULL,
                reviewer_id TEXT NOT NULL, rationale TEXT NOT NULL,
                review_sha256 TEXT NOT NULL UNIQUE,
                FOREIGN KEY(candidate_id) REFERENCES ai_candidates(candidate_id))""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS ai_chief_reviews_no_update
                BEFORE UPDATE ON ai_chief_reviews
                BEGIN SELECT RAISE(ABORT, 'chief review ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS ai_chief_reviews_no_delete
                BEFORE DELETE ON ai_chief_reviews
                BEGIN SELECT RAISE(ABORT, 'chief review ledger is append-only'); END""")

    def append_candidate(self, candidate: dict) -> dict:
        digest = _sha(candidate)
        candidate_id = "IAI-" + uuid4().hex
        created_at = datetime.now(timezone.utc).isoformat()
        encoded = _canonical(candidate)
        with sqlite3.connect(self.path) as db:
            existing = db.execute(
                "SELECT candidate_id,created_at,candidate_json,candidate_sha256 FROM ai_candidates WHERE candidate_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                return self._candidate_public(existing[0], existing[1], existing[2], existing[3])
            db.execute("INSERT INTO ai_candidates VALUES(?,?,?,?)", (candidate_id, created_at, digest, encoded))
        return self._candidate_public(candidate_id, created_at, encoded, digest)

    @staticmethod
    def _candidate_public(candidate_id: str, created_at: str, encoded: str, digest: str) -> dict:
        return {
            "candidate_id": candidate_id, "created_at": created_at,
            "candidate_sha256": digest, "candidate": json.loads(encoded),
            "family": "INDEPENDENT_AI", "source_trust": "EXTERNAL_MODEL_OUTPUT_UNVERIFIED",
            "scientific_status": "NOT_CERTIFIED", "review_status": "PENDING_CHIEF_REVIEW",
            "decision_authority": "RESEARCH_CANDIDATE_ONLY",
            "promotion": "FORBIDDEN", "signal_emission": "DISABLED", "trading": "DISABLED",
        }

    def get_candidate(self, candidate_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT created_at,candidate_json,candidate_sha256 FROM ai_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
        if row is None:
            return None
        candidate = json.loads(row[1])
        if _sha(candidate) != row[2]:
            raise RuntimeError("independent-AI candidate ledger integrity failure")
        return self._candidate_public(candidate_id, row[0], row[1], row[2])

    def list_candidates(self, scope_id: str | None = None, limit: int = 100) -> list[dict]:
        bounded = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT candidate_id FROM ai_candidates ORDER BY created_at DESC LIMIT ?", (bounded,)).fetchall()
        items = [self.get_candidate(row[0]) for row in rows]
        if scope_id:
            if scope_id not in _SCOPES:
                raise ValueError("unknown independent-AI scope")
            items = [item for item in items if item["candidate"]["scope_id"] == scope_id]
        if any(item is None for item in items):
            raise RuntimeError("independent-AI candidate ledger changed during listing")
        return items

    def append_review(self, candidate_id: str, verdict: str, reviewer_id: str, rationale: str) -> dict:
        if verdict not in _VERDICTS:
            raise ValueError("unsupported chief-review verdict")
        if self.get_candidate(candidate_id) is None:
            raise KeyError("candidate not found")
        payload = {
            "candidate_id": candidate_id, "verdict": verdict,
            "reviewer_id": reviewer_id, "rationale": rationale,
            "authority": "CHIEF_SHADOW_REVIEW_ONLY",
            "scientific_gate_status": "NOT_GRANTED_BY_THIS_REVIEW",
            "live_promotion": "FORBIDDEN", "signal_emission": "DISABLED", "trading": "DISABLED",
        }
        digest = _sha(payload)
        review_id = "IAIR-" + uuid4().hex
        created_at = datetime.now(timezone.utc).isoformat()
        encoded = _canonical(payload)
        with sqlite3.connect(self.path) as db:
            existing = db.execute("SELECT review_id,created_at FROM ai_chief_reviews WHERE review_sha256=?", (digest,)).fetchone()
            if existing:
                return {"review_id": existing[0], "created_at": existing[1], **payload, "review_sha256": digest}
            db.execute("INSERT INTO ai_chief_reviews VALUES(?,?,?,?,?,?,?)", (
                review_id, candidate_id, created_at, verdict, reviewer_id, rationale, digest,
            ))
        return {"review_id": review_id, "created_at": created_at, **payload, "review_sha256": digest}

    def list_reviews(self, candidate_id: str, limit: int = 100) -> list[dict]:
        bounded = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT review_id,created_at,verdict,reviewer_id,rationale,review_sha256 FROM ai_chief_reviews WHERE candidate_id=? ORDER BY created_at DESC LIMIT ?",
                (candidate_id, bounded),
            ).fetchall()
        result = []
        for row in rows:
            payload = {
                "candidate_id": candidate_id, "verdict": row[2], "reviewer_id": row[3],
                "rationale": row[4], "authority": "CHIEF_SHADOW_REVIEW_ONLY",
                "scientific_gate_status": "NOT_GRANTED_BY_THIS_REVIEW",
                "live_promotion": "FORBIDDEN", "signal_emission": "DISABLED", "trading": "DISABLED",
            }
            if _sha(payload) != row[5]:
                raise RuntimeError("chief-review ledger integrity failure")
            result.append({"review_id": row[0], "created_at": row[1], **payload, "review_sha256": row[5]})
        return result


REGISTRY = IndependentAIFamilyRegistry(str(DATA_DIR / "independent_ai_family.sqlite3"))
SNAPSHOTS = SnapshotRegistry(str(DATA_DIR / "snapshots.sqlite3"))
router = APIRouter(prefix="/api/research/independent-ai", tags=["independent-ai-family"])


def _authorize(authorization: str | None) -> None:
    token = os.getenv("IMI_API_TOKEN", "")
    if os.getenv("IMI_ENV", "production") == "development" and not token:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if len(token) < 32 or not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Unauthorized")


def _authorize_chief(authorization: str | None, chief_token: str | None) -> None:
    """Require both the general API token and a separate Chief-only credential in production."""
    _authorize(authorization)
    token = os.getenv("IMI_CHIEF_REVIEW_TOKEN", "")
    if os.getenv("IMI_ENV", "production") == "development" and not token:
        return
    if len(token) < 32 or hmac.compare_digest(token, os.getenv("IMI_API_TOKEN", "")):
        raise HTTPException(status_code=503, detail="A distinct 32-character Chief credential must be configured")
    supplied = (chief_token or "").strip()
    if not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Chief authorization required")


def _approved_providers() -> set[str]:
    return {item.strip() for item in os.getenv("IMI_APPROVED_SPECIALIST_PROVIDERS", "").split(",") if item.strip()}


@router.get("/manifest")
def independent_ai_manifest(authorization: str | None = Header(default=None)):
    _authorize(authorization)
    return {
        "family_id": "FAMILY-INDEPENDENT-AI-001",
        "family": "INDEPENDENT_AI",
        "status": "SPECIFIED_AND_CANDIDATE_LEDGER_IMPLEMENTED",
        "scopes": [{"scope_id": key, "horizon": value} for key, value in _SCOPES.items()],
        "provider_status": "NOT_CONNECTED" if not _approved_providers() else "ALLOWLIST_CONFIGURED_CONNECTION_UNVERIFIED",
        "decision_authority": "RESEARCH_CANDIDATE_ONLY",
        "chief_verdicts": sorted(_VERDICTS),
        "scientific_certification": "SEPARATE_INDEPENDENT_FINAL_CHAIN_REQUIRED",
        "signal_emission": "DISABLED", "broker_and_order_routing": "DISABLED",
        "automatic_promotion": "FORBIDDEN", "trading": "DISABLED",
    }


@router.post("/candidates")
def submit_independent_ai_candidate(body: CandidateInput, authorization: str | None = Header(default=None)):
    _authorize(authorization)
    approved = _approved_providers()
    if not approved:
        raise HTTPException(status_code=503, detail="No external AI provider is operator-approved; no model is connected")
    try:
        candidate = validate_candidate(body.candidate, approved)
        snapshot = SNAPSHOTS.get(candidate["snapshot_id"])
        if snapshot is None:
            raise HTTPException(status_code=422, detail="Candidate references an unknown verified market snapshot")
        if snapshot.get("checksum_sha256") != candidate["snapshot_sha256"] or snapshot.get("symbol", "").upper() != candidate["symbol"]:
            raise HTTPException(status_code=422, detail="Candidate snapshot checksum or symbol binding failed")
        return REGISTRY.append_candidate(candidate)
    except PermissionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/candidates")
def list_independent_ai_candidates(
    scope_id: str | None = None, limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        return {"items": REGISTRY.list_candidates(scope_id, limit), "family": "INDEPENDENT_AI",
                "signal_emission": "DISABLED", "trading": "DISABLED"}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Independent-AI candidate ledger integrity error") from exc


@router.get("/chief/inbox")
def independent_ai_chief_inbox(
    limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
    chief_authorization: str | None = Header(default=None, alias="X-IMI-Chief-Token"),
):
    """Chief-facing inbox for independently generated candidates and their latest verdict."""
    _authorize_chief(authorization, chief_authorization)
    try:
        items = []
        for candidate in REGISTRY.list_candidates(limit=limit):
            reviews = REGISTRY.list_reviews(candidate["candidate_id"], limit=1)
            items.append({
                "candidate": candidate,
                "latest_chief_review": reviews[0] if reviews else None,
                "inbox_status": reviews[0]["verdict"] if reviews else "PENDING_CHIEF_REVIEW",
            })
        return {
            "recipient": "CHIEF-DECISION-ENGINEER-001",
            "items": items,
            "delivery_semantics": "AUTHENTICATED_PULL_INBOX",
            "scientific_certification": "NOT_GRANTED_BY_INBOX_OR_REVIEW",
            "signal_emission": "DISABLED",
            "trading": "DISABLED",
        }
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Independent-AI Chief inbox integrity error") from exc


@router.post("/candidates/{candidate_id}/chief-review")
def chief_review_independent_ai_candidate(
    candidate_id: str, body: ChiefReviewInput, authorization: str | None = Header(default=None),
    chief_authorization: str | None = Header(default=None, alias="X-IMI-Chief-Token"),
):
    _authorize_chief(authorization, chief_authorization)
    if body.reviewer_id != "CHIEF-DECISION-ENGINEER-001":
        raise HTTPException(status_code=403, detail="Only the designated chief identity may record a chief verdict")
    if body.verdict not in _VERDICTS:
        raise HTTPException(status_code=422, detail="Unsupported chief-review verdict")
    try:
        return REGISTRY.append_review(candidate_id, body.verdict, body.reviewer_id, body.rationale)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Independent-AI candidate not found") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/candidates/{candidate_id}/chief-reviews")
def list_independent_ai_chief_reviews(
    candidate_id: str, limit: int = Query(default=100, ge=1, le=500),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    if REGISTRY.get_candidate(candidate_id) is None:
        raise HTTPException(status_code=404, detail="Independent-AI candidate not found")
    try:
        return {"items": REGISTRY.list_reviews(candidate_id, limit),
                "authority": "CHIEF_SHADOW_REVIEW_ONLY", "scientific_certification": "NOT_GRANTED"}
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=500, detail="Chief-review ledger integrity error") from exc
