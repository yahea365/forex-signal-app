"""Authenticated HTTP API for research-only tool specialization profiles."""
from __future__ import annotations

import hmac
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.research.tool_specialization import ToolSpecializationRegistry

BASE = Path(__file__).resolve().parents[2]
DATA_DIR = BASE / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
REGISTRY = ToolSpecializationRegistry(str(DATA_DIR / "tool_specialization.sqlite3"))
router = APIRouter(prefix="/api/research/tools/specializations", tags=["research-tool-specialization"])


def _authorize(authorization: str | None) -> None:
    token = os.getenv("IMI_API_TOKEN", "")
    environment = os.getenv("IMI_ENV", "production")
    if environment == "development" and not token:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(supplied, token):
        raise HTTPException(status_code=401, detail="Unauthorized")


class ProfileInput(BaseModel):
    profile: dict[str, Any]


class EvidenceInput(BaseModel):
    evidence: dict[str, Any]


class SelectionInput(BaseModel):
    context: dict[str, Any]
    min_effective_n: int = Field(default=30, ge=1, le=1_000_000)
    min_date_clusters: int = Field(default=10, ge=1, le=100_000)


@router.post("/profiles")
def register_tool_specialization_profile(
    body: ProfileInput, authorization: str | None = Header(default=None)
):
    _authorize(authorization)
    try:
        return REGISTRY.register_profile(body.profile)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/profiles")
def list_tool_specialization_profiles(
    tool_id: str | None = None,
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        return {"items": REGISTRY.list_profiles(tool_id)}
    except (ValueError, TypeError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail="Tool specialization profile ledger error") from exc


@router.post("/evidence")
def append_tool_specialization_evidence(
    body: EvidenceInput, authorization: str | None = Header(default=None)
):
    _authorize(authorization)
    try:
        return REGISTRY.append_evidence(body.evidence)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/evidence")
def list_tool_specialization_evidence(
    profile_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=2000),
    authorization: str | None = Header(default=None),
):
    _authorize(authorization)
    try:
        return {"items": REGISTRY.list_evidence(profile_id, limit)}
    except (ValueError, TypeError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail="Tool specialization evidence ledger integrity error") from exc


@router.post("/select")
def select_tool_specializations(
    body: SelectionInput, authorization: str | None = Header(default=None)
):
    _authorize(authorization)
    try:
        result = REGISTRY.select(
            body.context,
            min_effective_n=body.min_effective_n,
            min_date_clusters=body.min_date_clusters,
        )
        result["selection_use"] = "RESEARCH_ROUTING_ONLY"
        result["signal_emission"] = "DISABLED"
        result["source_trust"] = "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED"
        return result
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
