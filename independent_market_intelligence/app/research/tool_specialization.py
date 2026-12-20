"""Evidence-gated specialization registry for research tools.

A tool keeps one stable identity and may have many reusable scope profiles.
Performance evidence is always matched to the exact observed market context;
a broad profile never licenses borrowing results from another symbol/session/
regime/event/horizon. This module is research-only and cannot authorize signals.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
HORIZONS = FAMILIES
SESSIONS = {"ASIA", "LONDON", "NEW_YORK", "OVERLAP", "OFF_HOURS", "UNKNOWN"}
REGIMES = {"TRENDING", "RANGING", "HIGH_VOLATILITY", "LOW_VOLATILITY", "TRANSITION", "UNKNOWN"}
EVENT_CONTEXTS = {"PRE_RELEASE", "RELEASE", "POST_RELEASE", "NO_EVENT", "UNKNOWN"}
ANY = "ANY"
REGISTRY_ID = "TOOL-SPECIALIZATION-REGISTRY-001"
TOOL_ID_RE = re.compile(r"^[A-Z][A-Z0-9._-]{2,63}$")
SYMBOL_RE = re.compile(r"^[A-Z0-9._-]{2,24}$")
DIMENSIONS = ("symbol", "family", "horizon", "session", "regime", "event_context", "event_type")


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _token(value: Any, name: str, allowed: set[str] | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    result = value.strip().upper()
    if len(result) > 64 or not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*", result):
        raise ValueError(f"{name} has an invalid identifier")
    if allowed is not None and result not in allowed:
        raise ValueError(f"unsupported {name}: {result}")
    return result


def _event_token(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    result = " ".join(value.strip().upper().split())
    if len(result) > 64 or any(ord(char) < 32 for char in result):
        raise ValueError(f"{name} has an invalid identifier")
    return result


def normalize_context(context: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(context, dict):
        raise ValueError("selection context must be an object")
    required = ("symbol", "family", "horizon", "session", "regime", "event_context", "event_type")
    if any(key not in context for key in required):
        raise ValueError("selection context is missing required dimensions")
    symbol = _token(context["symbol"], "symbol")
    if not SYMBOL_RE.fullmatch(symbol):
        raise ValueError("symbol has an invalid format")
    pair_families = context.get("pair_families", [])
    if not isinstance(pair_families, (list, tuple)):
        raise ValueError("pair_families must be a list")
    normalized_families = sorted({_token(x, "pair family") for x in pair_families})
    if ANY in normalized_families:
        raise ValueError("ANY is a profile wildcard and cannot describe an observed pair family")
    if len(normalized_families) > 32:
        raise ValueError("pair_families exceeds the maximum of 32 labels")
    return {
        "symbol": symbol,
        "pair_families": normalized_families,
        "family": _token(context["family"], "family", FAMILIES),
        "horizon": _token(context["horizon"], "horizon", HORIZONS),
        "session": _token(context["session"], "session", SESSIONS),
        "regime": _token(context["regime"], "regime", REGIMES),
        "event_context": _token(context["event_context"], "event_context", EVENT_CONTEXTS),
        "event_type": _event_token(context["event_type"], "event_type"),
    }


def normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(profile, dict):
        raise ValueError("tool profile must be an object")
    required = ("tool_id", "symbol", "pair_families", "family", "horizon",
                "session", "regime", "event_context", "event_type")
    if any(key not in profile for key in required):
        raise ValueError("tool profile is missing required scope dimensions")
    tool_id = _token(profile["tool_id"], "tool_id")
    if not TOOL_ID_RE.fullmatch(tool_id):
        raise ValueError("tool_id must be a stable identifier such as TOOL-MOMENTUM-001")

    symbol = _token(profile["symbol"], "profile symbol")
    if symbol != ANY and not SYMBOL_RE.fullmatch(symbol):
        raise ValueError("profile symbol has an invalid format")

    pair_families = profile["pair_families"]
    if not isinstance(pair_families, (list, tuple)) or not pair_families:
        raise ValueError("pair_families must be a non-empty list; use ['ANY'] for a general profile")
    families = sorted({_token(x, "pair family") for x in pair_families})
    if len(families) > 32:
        raise ValueError("pair_families exceeds the maximum of 32 labels")
    if ANY in families and len(families) != 1:
        raise ValueError("ANY cannot be combined with named pair families")

    dimensions = {
        "family": FAMILIES, "horizon": HORIZONS, "session": SESSIONS,
        "regime": REGIMES, "event_context": EVENT_CONTEXTS,
    }
    clean: dict[str, Any] = {"tool_id": tool_id, "symbol": symbol, "pair_families": families}
    for key, allowed in dimensions.items():
        value = _token(profile[key], f"profile {key}")
        if value != ANY and value not in allowed:
            raise ValueError(f"unsupported profile {key}: {value}")
        clean[key] = value
    event_type = _event_token(profile["event_type"], "profile event_type")
    clean["event_type"] = event_type
    clean["profile_label"] = str(profile.get("profile_label", "")).strip()[:100]
    clean["profile_version"] = str(profile.get("profile_version", "1")).strip() or "1"
    clean["profile_id"] = "TSP-" + canonical_sha256(clean)[:20].upper()
    return clean


def profile_matches(profile: dict[str, Any], context: dict[str, Any]) -> bool:
    p = normalize_profile(profile) if "profile_id" not in profile else profile
    c = normalize_context(context)
    for dimension in DIMENSIONS:
        scope = p[dimension]
        observed = c[dimension]
        if scope != ANY and scope != observed:
            return False
    pair_scope = p["pair_families"]
    return pair_scope == [ANY] or bool(set(pair_scope).intersection(c["pair_families"]))


def _validate_evidence(record: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise ValueError("specialization evidence must be an object")
    required = ("profile_id", "tool_id", "context", "effective_oos_n",
                "independent_date_clusters", "net_expectancy_lcb_bps",
                "all_costs_included", "temporal_holdout_passed",
                "multiple_testing_adjusted", "independent_review_passed",
                "provenance_verified", "evidence_refs")
    if any(key not in record for key in required):
        raise ValueError("specialization evidence is missing required fields")
    if record["profile_id"] != profile["profile_id"] or record["tool_id"] != profile["tool_id"]:
        raise ValueError("evidence must bind to the exact registered tool profile")
    context = normalize_context(record["context"])
    if not profile_matches(profile, context):
        raise ValueError("profile scope does not cover the evidence context")
    for key in ("effective_oos_n", "independent_date_clusters"):
        value = record[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{key} must be a non-negative integer")
    value = record["net_expectancy_lcb_bps"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("net_expectancy_lcb_bps must be finite")
    refs = record["evidence_refs"]
    if not isinstance(refs, list) or not refs or len(refs) > 50:
        raise ValueError("between 1 and 50 content-addressed evidence references are required")
    normalized_refs = []
    seen = set()
    for ref in refs:
        if not isinstance(ref, dict) or set(ref) != {"reference", "sha256"}:
            raise ValueError("evidence refs must contain exactly reference and sha256")
        reference, digest = ref["reference"], ref["sha256"]
        if not isinstance(reference, str) or not reference.strip() or len(reference.strip()) > 256:
            raise ValueError("evidence reference is required and must be at most 256 characters")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError("evidence reference requires a SHA-256 digest")
        key = (reference.strip(), digest.lower())
        if key in seen:
            raise ValueError("duplicate evidence reference")
        seen.add(key)
        normalized_refs.append({"reference": key[0], "sha256": key[1]})
    forbidden = {"candles", "prices", "returns", "trades", "raw_data", "aligned_samples"}
    if forbidden.intersection(record):
        raise ValueError("raw market samples must not be stored in the specialization registry")
    clean = {
        "profile_id": profile["profile_id"], "tool_id": profile["tool_id"],
        "context": context, "effective_oos_n": record["effective_oos_n"],
        "independent_date_clusters": record["independent_date_clusters"],
        "net_expectancy_lcb_bps": float(value),
        "all_costs_included": record["all_costs_included"] is True,
        "temporal_holdout_passed": record["temporal_holdout_passed"] is True,
        "multiple_testing_adjusted": record["multiple_testing_adjusted"] is True,
        "independent_review_passed": record["independent_review_passed"] is True,
        "provenance_verified": record["provenance_verified"] is True,
        "evidence_refs": sorted(normalized_refs, key=lambda x: (x["reference"], x["sha256"])),
        "notes": str(record.get("notes", "")).strip()[:1000],
    }
    if record.get("operationally_approved") is True:
        raise ValueError("research specialization evidence cannot authorize operational promotion")
    return clean


class ToolSpecializationRegistry:
    """Append-only SQLite registry for tool identities, profiles and OOS evidence."""

    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS tool_profiles (
                    profile_id TEXT PRIMARY KEY,
                    tool_id TEXT NOT NULL,
                    profile_json TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS tool_specialization_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL REFERENCES tool_profiles(profile_id),
                    context_sha256 TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_specialization_profile ON tool_specialization_evidence(profile_id, recorded_at)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_specialization_evidence_digest ON tool_specialization_evidence(evidence_sha256)")
            for table in ("tool_profiles", "tool_specialization_evidence"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_update
                    BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_delete
                    BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'append-only registry'); END""")

    def register_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        clean = normalize_profile(profile)
        encoded = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        digest = canonical_sha256(clean)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            existing = db.execute("SELECT profile_json, profile_sha256 FROM tool_profiles WHERE profile_id=?", (clean["profile_id"],)).fetchone()
            if existing:
                if existing != (encoded, digest):
                    raise ValueError("profile identity collision")
                return {**clean, "created": False, "profile_sha256": digest}
            db.execute("INSERT INTO tool_profiles VALUES(?,?,?,?,?)",
                       (clean["profile_id"], clean["tool_id"], encoded, digest, now))
        return {**clean, "created": True, "profile_sha256": digest}

    def list_profiles(self, tool_id: str | None = None) -> list[dict[str, Any]]:
        query, params = "SELECT profile_json, profile_sha256 FROM tool_profiles", ()
        if tool_id:
            query += " WHERE tool_id=?"
            params = (_token(tool_id, "tool_id"),)
        query += " ORDER BY tool_id, profile_id"
        with sqlite3.connect(self.path) as db:
            rows = db.execute(query, params).fetchall()
        result = []
        for encoded, digest in rows:
            profile = json.loads(encoded)
            if canonical_sha256(profile) != digest:
                raise ValueError("tool profile integrity check failed")
            result.append(profile)
        return result

    def append_evidence(self, record: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(record, dict) or not isinstance(record.get("profile_id"), str):
            raise ValueError("registered profile_id is required")
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT profile_json, profile_sha256 FROM tool_profiles WHERE profile_id=?",
                             (record["profile_id"],)).fetchone()
        if not row:
            raise ValueError("unknown tool specialization profile")
        profile = json.loads(row[0])
        if canonical_sha256(profile) != row[1]:
            raise ValueError("tool profile integrity check failed")
        clean = _validate_evidence(record, profile)
        encoded = json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        digest = canonical_sha256(clean)
        evidence_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        context_digest = canonical_sha256(clean["context"])
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT evidence_id,recorded_at,evidence_json FROM tool_specialization_evidence WHERE evidence_sha256=?",
                (digest,),
            ).fetchone()
            if existing:
                if existing[2] != encoded:
                    raise ValueError("specialization evidence digest collision")
                return {
                    "evidence_id": existing[0], "profile_id": profile["profile_id"],
                    "evidence_sha256": digest, "recorded_at": existing[1],
                    "evidence": clean, "idempotent_replay": True,
                    "source_trust": "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED",
                    "promotion": "FORBIDDEN",
                }
            prior_rows = db.execute(
                "SELECT evidence_id,recorded_at,evidence_json FROM tool_specialization_evidence WHERE profile_id=? AND context_sha256=?",
                (profile["profile_id"], context_digest),
            ).fetchall()
            for prior in prior_rows:
                prior_evidence = json.loads(prior[2])
                if prior_evidence.get("evidence_refs") == clean["evidence_refs"]:
                    raise ValueError("the same evidence references are already bound to this profile and context")
            db.execute("INSERT INTO tool_specialization_evidence VALUES(?,?,?,?,?,?)",
                       (evidence_id, profile["profile_id"], context_digest, digest, encoded, now))
        return {
            "evidence_id": evidence_id, "profile_id": profile["profile_id"],
            "evidence_sha256": digest, "recorded_at": now, "evidence": clean,
            "idempotent_replay": False,
            "source_trust": "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED",
            "promotion": "FORBIDDEN",
        }

    def list_evidence(self, profile_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit must be an integer")
        limit = min(max(limit, 1), 2000)
        query = "SELECT evidence_id,profile_id,context_sha256,evidence_sha256,evidence_json,recorded_at FROM tool_specialization_evidence"
        params: tuple[Any, ...] = ()
        if profile_id:
            query += " WHERE profile_id=?"
            params = (profile_id,)
        query += " ORDER BY recorded_at DESC LIMIT ?"
        with sqlite3.connect(self.path) as db:
            rows = db.execute(query, (*params, limit)).fetchall()
        result = []
        for evidence_id, pid, context_hash, digest, encoded, recorded_at in rows:
            evidence = json.loads(encoded)
            if canonical_sha256(evidence) != digest or canonical_sha256(evidence["context"]) != context_hash:
                raise ValueError("tool specialization evidence integrity check failed")
            result.append({"evidence_id": evidence_id, "profile_id": pid,
                           "evidence_sha256": digest, "recorded_at": recorded_at,
                           "evidence": evidence,
                           "source_trust": "CALLER_ATTESTED_NOT_VENDOR_AUTHENTICATED",
                           "promotion": "FORBIDDEN"})
        return result

    def select(self, context: dict[str, Any], min_effective_n: int = 30,
               min_date_clusters: int = 10) -> dict[str, Any]:
        return select_specialized_tools(context, self.list_profiles(),
                                        [x["evidence"] for x in self.list_evidence()],
                                        min_effective_n, min_date_clusters)


def select_specialized_tools(context: dict[str, Any], profiles: list[dict[str, Any]],
                             evidence_records: list[dict[str, Any]],
                             min_effective_n: int = 30,
                             min_date_clusters: int = 10) -> dict[str, Any]:
    observed = normalize_context(context)
    for name, value in (("min_effective_n", min_effective_n), ("min_date_clusters", min_date_clusters)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if not isinstance(profiles, list) or not isinstance(evidence_records, list):
        raise ValueError("profiles and evidence_records must be lists")

    matched_profiles = []
    for raw in profiles:
        try:
            profile = normalize_profile(raw)
        except (TypeError, ValueError):
            continue
        if profile_matches(profile, observed):
            matched_profiles.append(profile)
    profile_map = {p["profile_id"]: p for p in matched_profiles}
    eligible_by_profile: dict[str, dict[str, Any]] = {}
    rejected = []
    evidence_identity_counts: dict[str, int] = {}
    for candidate in evidence_records:
        if not isinstance(candidate, dict):
            continue
        profile = profile_map.get(candidate.get("profile_id"))
        if profile is None:
            continue
        try:
            candidate_clean = _validate_evidence(candidate, profile)
        except (TypeError, ValueError):
            continue
        if candidate_clean["context"] != observed:
            continue
        identity = canonical_sha256({
            "profile_id": candidate_clean["profile_id"],
            "context": candidate_clean["context"],
            "evidence_refs": candidate_clean["evidence_refs"],
        })
        evidence_identity_counts[identity] = evidence_identity_counts.get(identity, 0) + 1
    for item in evidence_records:
        if not isinstance(item, dict):
            rejected.append({"profile_id": None, "reasons": ["malformed_evidence_record"]})
            continue
        pid = item.get("profile_id")
        profile = profile_map.get(pid)
        if profile is None:
            continue
        try:
            candidate_context = normalize_context(item.get("context", {}))
        except (TypeError, ValueError) as exc:
            rejected.append({"profile_id": pid, "reasons": ["invalid_evidence:" + str(exc)]})
            continue
        if candidate_context != observed:
            continue
        try:
            clean = _validate_evidence(item, profile)
        except (TypeError, ValueError) as exc:
            rejected.append({"profile_id": pid, "reasons": ["invalid_evidence:" + str(exc)]})
            continue
        identity = canonical_sha256({
            "profile_id": clean["profile_id"],
            "context": clean["context"],
            "evidence_refs": clean["evidence_refs"],
        })
        if evidence_identity_counts.get(identity, 0) > 1:
            rejected.append({"profile_id": pid, "tool_id": profile["tool_id"],
                             "reasons": ["duplicate_evidence_source_references"]})
            continue
        reasons = []
        if clean["effective_oos_n"] < min_effective_n:
            reasons.append("insufficient_effective_oos_sample")
        if clean["independent_date_clusters"] < min_date_clusters:
            reasons.append("insufficient_independent_date_clusters")
        if clean["net_expectancy_lcb_bps"] <= 0:
            reasons.append("non_positive_net_expectancy_lower_bound")
        for field, reason in (
            ("all_costs_included", "all_transaction_costs_not_verified"),
            ("temporal_holdout_passed", "untouched_temporal_holdout_not_passed"),
            ("multiple_testing_adjusted", "multiple_testing_not_controlled"),
            ("independent_review_passed", "independent_review_not_passed"),
            ("provenance_verified", "data_provenance_not_verified"),
        ):
            if clean[field] is not True:
                reasons.append(reason)
        if reasons:
            rejected.append({"profile_id": pid, "tool_id": profile["tool_id"], "reasons": reasons})
        else:
            specificity = sum(profile[d] != ANY for d in DIMENSIONS) + (profile["pair_families"] != [ANY])
            candidate = {
                "tool_id": profile["tool_id"], "profile_id": pid,
                "profile_label": profile["profile_label"], "specificity": specificity,
                "effective_oos_n": clean["effective_oos_n"],
                "independent_date_clusters": clean["independent_date_clusters"],
                "net_expectancy_lcb_bps": clean["net_expectancy_lcb_bps"],
                "evidence_refs": clean["evidence_refs"],
                "evidence_sha256": canonical_sha256(clean),
            }
            rank = (specificity, candidate["net_expectancy_lcb_bps"],
                    candidate["effective_oos_n"], candidate["independent_date_clusters"])
            previous = eligible_by_profile.get(pid)
            previous_rank = (
                previous["specificity"], previous["net_expectancy_lcb_bps"],
                previous["effective_oos_n"], previous["independent_date_clusters"]
            ) if previous else None
            if previous_rank is None or rank > previous_rank:
                eligible_by_profile[pid] = candidate

    eligible = list(eligible_by_profile.values())
    eligible.sort(key=lambda x: (x["specificity"], x["net_expectancy_lcb_bps"],
                                 x["effective_oos_n"], x["tool_id"], x["profile_id"]), reverse=True)
    return {
        "registry_id": REGISTRY_ID,
        "context": observed,
        "selected_tools": eligible,
        "eligible_tool_ids": list(dict.fromkeys(x["tool_id"] for x in eligible)),
        "rejected_evidence": rejected,
        "selection_status": "EVIDENCE_BACKED_RESEARCH_SELECTION" if eligible else "BASELINE_ONLY_NO_QUALIFIED_SPECIALIST",
        "baseline_retained": True,
        "opportunity_suppression": "NOT_AUTHORIZED_BY_TOOL_SPECIALIZATION",
        "cross_segment_borrowing": "FORBIDDEN",
        "operational_promotion": "FORBIDDEN",
        "evidence_boundary": "Evidence is caller-attested metadata; vendor authenticity and scientific validity require separate verification.",
    }
