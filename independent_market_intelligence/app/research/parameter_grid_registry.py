"""Immutable, content-addressed preregistration for walk-forward parameter grids.

This registry freezes the candidate set and evaluation assumptions before an
OOS evaluation is run. It is not, by itself, a confirmatory statistical result.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
import hashlib
import json
import sqlite3
from uuid import uuid4

CONTRACT_VERSION = "imi-parameter-grid-v2"
FAMILY_HOLD_BARS = {
    "SCALP": 1,
    "SWING": 3,
    "MULTI_DAY": 12,
    "FUTURE_TURNING_POINT": 3,
}
SELECTION_RULE = "MAX_TRAINING_NET_RETURN_STABLE_FIRST"
_REQUIRED_KEYS = {
    "contract_version",
    "scientific_preregistration_id",
    "scientific_preregistration_sha256",
    "method_id",
    "method_sha256",
    "family",
    "snapshot_id",
    "snapshot_sha256",
    "candidate_grid",
    "folds",
    "min_oos_trades",
    "hold_bars",
    "purge_gap_bars",
    "selection_rule",
    "cost_model",
    "data_plan",
}


def canonical_json(value: dict) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("parameter-grid specification must be finite canonical JSON") from exc


def _is_sha256(value: object) -> bool:
    return (isinstance(value, str) and len(value) == 64 and
            all(char in "0123456789abcdef" for char in value.lower()))


def _nonempty(value: object, name: str, limit: int = 128) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError(f"{name} must be a non-empty string of at most {limit} characters")
    return value.strip()


class ParameterGridPreregistrationRegistry:
    def __init__(self, path: str):
        self.path = path
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS parameter_grid_preregistrations(
                grid_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                grid_sha256 TEXT NOT NULL UNIQUE,
                specification_json TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS parameter_grid_no_update
                BEFORE UPDATE ON parameter_grid_preregistrations
                BEGIN SELECT RAISE(ABORT, 'parameter-grid preregistration ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS parameter_grid_no_delete
                BEFORE DELETE ON parameter_grid_preregistrations
                BEGIN SELECT RAISE(ABORT, 'parameter-grid preregistration ledger is append-only'); END""")

    @staticmethod
    def validate(spec: dict) -> dict:
        if not isinstance(spec, dict):
            raise ValueError("parameter-grid specification must be an object")
        if set(spec) != _REQUIRED_KEYS:
            missing = sorted(_REQUIRED_KEYS - set(spec))
            unknown = sorted(set(spec) - _REQUIRED_KEYS)
            raise ValueError(f"parameter-grid keys mismatch; missing={missing}, unknown={unknown}")
        if spec.get("contract_version") != CONTRACT_VERSION:
            raise ValueError(f"contract_version must be {CONTRACT_VERSION}")

        _nonempty(spec.get("scientific_preregistration_id"), "scientific_preregistration_id")
        if not _is_sha256(spec.get("scientific_preregistration_sha256")):
            raise ValueError("scientific_preregistration_sha256 must be a SHA-256 digest")
        _nonempty(spec.get("method_id"), "method_id")
        if not _is_sha256(spec.get("method_sha256")):
            raise ValueError("method_sha256 must be a SHA-256 digest")
        family = spec.get("family")
        if family not in FAMILY_HOLD_BARS:
            raise ValueError("family must be one of the four research horizons")

        _nonempty(spec.get("snapshot_id"), "snapshot_id")
        if not _is_sha256(spec.get("snapshot_sha256")):
            raise ValueError("snapshot_sha256 must be a SHA-256 digest")

        candidates = spec.get("candidate_grid")
        if not isinstance(candidates, list) or not 2 <= len(candidates) <= 64:
            raise ValueError("candidate_grid must contain between 2 and 64 candidates")
        seen = set()
        seen_hypotheses = set()
        for candidate in candidates:
            if not isinstance(candidate, dict) or set(candidate) != {"fast", "slow", "hypothesis_id"}:
                raise ValueError("each candidate must contain fast, slow and a preregistered hypothesis_id")
            hypothesis_id = _nonempty(candidate.get("hypothesis_id"), "candidate hypothesis_id")
            if hypothesis_id in seen_hypotheses:
                raise ValueError("candidate hypothesis_id values must be unique")
            seen_hypotheses.add(hypothesis_id)
            fast, slow = candidate["fast"], candidate["slow"]
            if (isinstance(fast, bool) or not isinstance(fast, int) or
                isinstance(slow, bool) or not isinstance(slow, int) or
                fast < 2 or fast >= slow or slow > 150):
                raise ValueError("candidate periods must satisfy 2 <= fast < slow <= 150")
            pair = (fast, slow)
            if pair in seen:
                raise ValueError("candidate_grid must not contain duplicates")
            seen.add(pair)

        folds = spec.get("folds")
        if isinstance(folds, bool) or not isinstance(folds, int) or not 2 <= folds <= 8:
            raise ValueError("folds must be an integer from 2 to 8")
        minimum = spec.get("min_oos_trades")
        if isinstance(minimum, bool) or not isinstance(minimum, int) or not 1 <= minimum <= 10000:
            raise ValueError("min_oos_trades must be an integer from 1 to 10000")
        hold = spec.get("hold_bars")
        if isinstance(hold, bool) or not isinstance(hold, int) or hold != FAMILY_HOLD_BARS[family]:
            raise ValueError("hold_bars must match the fixed horizon for this family")
        purge = spec.get("purge_gap_bars")
        if isinstance(purge, bool) or not isinstance(purge, int) or purge < hold or purge > 10000:
            raise ValueError("purge_gap_bars must be an integer at least as large as hold_bars")
        if spec.get("selection_rule") != SELECTION_RULE:
            raise ValueError(f"selection_rule must be {SELECTION_RULE}")

        costs = spec.get("cost_model")
        required_costs = {"spread_bps", "commission_bps", "slippage_bps", "swap_bps"}
        if not isinstance(costs, dict) or set(costs) != required_costs:
            raise ValueError("cost_model must declare spread, commission, slippage and swap")
        for value in costs.values():
            if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not isfinite(float(value)) or value < 0 or value > 100):
                raise ValueError("each transaction-cost component must be finite and in [0, 100] bps")

        data = spec.get("data_plan")
        if not isinstance(data, dict) or set(data) != {"provider", "license_reference", "dataset_version"}:
            raise ValueError("data_plan must declare provider, license_reference and dataset_version")
        for key in ("provider", "license_reference", "dataset_version"):
            _nonempty(data.get(key), f"data_plan.{key}", 256)
        return spec

    def append(self, specification: dict) -> dict:
        spec = self.validate(specification)
        encoded = canonical_json(spec)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        grid_id = str(uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        try:
            with sqlite3.connect(self.path) as db:
                db.execute("INSERT INTO parameter_grid_preregistrations VALUES(?,?,?,?)",
                           (grid_id, created_at, digest, encoded))
        except sqlite3.IntegrityError as exc:
            raise ValueError("identical parameter-grid preregistration already exists; records are immutable") from exc
        return {"grid_id": grid_id, "created_at": created_at,
                "grid_sha256": digest, "specification": spec, "immutable": True,
                "status": "PREREGISTERED_RESEARCH_ONLY",
                "confirmatory_status": "BLOCKED_PENDING_CANDIDATE_LEVEL_EVIDENCE",
                "promotion": "FORBIDDEN", "signal_emission": "DISABLED"}

    def get(self, grid_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute("""SELECT grid_id,created_at,grid_sha256,specification_json
                FROM parameter_grid_preregistrations WHERE grid_id=?""", (grid_id,)).fetchone()
        if row is None:
            return None
        try:
            stored_spec = json.loads(row[3])
            actual = hashlib.sha256(canonical_json(stored_spec).encode("utf-8")).hexdigest()
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("stored parameter-grid schema or canonicalization integrity failure") from exc
        if actual != row[2]:
            raise RuntimeError("stored parameter-grid digest integrity failure")
        try:
            spec = self.validate(stored_spec)
        except (TypeError,ValueError) as exc:
            raise RuntimeError("stored parameter-grid schema integrity failure") from exc
        return {"grid_id": row[0], "created_at": row[1], "grid_sha256": row[2],
                "specification": spec, "immutable": True}

    def list(self, limit: int = 100) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with sqlite3.connect(self.path) as db:
            rows = db.execute("""SELECT grid_id,created_at,grid_sha256,specification_json
                FROM parameter_grid_preregistrations ORDER BY created_at DESC LIMIT ?""",
                (limit,)).fetchall()
        result = []
        for row in rows:
            try:
                stored_spec = json.loads(row[3])
                actual = hashlib.sha256(canonical_json(stored_spec).encode("utf-8")).hexdigest()
            except (TypeError,ValueError,json.JSONDecodeError) as exc:
                raise RuntimeError("stored parameter-grid schema or canonicalization integrity failure") from exc
            if actual != row[2]:
                raise RuntimeError("stored parameter-grid digest integrity failure")
            try:
                spec = self.validate(stored_spec)
            except (TypeError,ValueError) as exc:
                raise RuntimeError("stored parameter-grid schema integrity failure") from exc
            result.append({"grid_id": row[0], "created_at": row[1],
                           "grid_sha256": row[2], "specification": spec,
                           "immutable": True})
        return result
