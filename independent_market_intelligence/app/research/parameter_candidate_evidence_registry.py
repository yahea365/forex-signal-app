"""Append-only evidence ledger for each frozen parameter-grid hypothesis.

This stores server-produced candidate OOS observations. It does not assert that
the method is mathematically verified or that the evidence is confirmatory.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _digest(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class ParameterCandidateEvidenceRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS parameter_candidate_evidence(
                evidence_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                grid_id TEXT NOT NULL,
                hypothesis_id TEXT NOT NULL,
                evidence_sha256 TEXT NOT NULL UNIQUE,
                evidence_json TEXT NOT NULL,
                UNIQUE(grid_id, hypothesis_id))""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS candidate_evidence_no_update
                BEFORE UPDATE ON parameter_candidate_evidence
                BEGIN SELECT RAISE(ABORT, 'candidate evidence ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS candidate_evidence_no_delete
                BEFORE DELETE ON parameter_candidate_evidence
                BEGIN SELECT RAISE(ABORT, 'candidate evidence ledger is append-only'); END""")

    @staticmethod
    def validate(record: dict) -> dict:
        required = {
            "grid_id", "grid_sha256", "scientific_preregistration_id",
            "scientific_preregistration_sha256", "snapshot_id", "snapshot_sha256",
            "hypothesis_id", "candidate", "family", "source", "source_license_ref",
            "provider_dataset_id", "costs_bps", "hold_bars", "folds", "observations",
            "evaluation_status",
        }
        if not isinstance(record, dict) or set(record) != required:
            raise ValueError("candidate evidence keys do not match the evidence contract")
        for key in ("grid_id", "scientific_preregistration_id", "snapshot_id",
                    "hypothesis_id", "source", "source_license_ref", "provider_dataset_id"):
            if not isinstance(record[key], str) or not record[key].strip():
                raise ValueError(f"{key} must be a non-empty string")
        for key in ("grid_sha256", "scientific_preregistration_sha256", "snapshot_sha256"):
            value = record[key]
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ValueError(f"{key} must be a SHA-256 digest")
        candidate = record["candidate"]
        if not isinstance(candidate, dict) or set(candidate) != {"fast", "slow"}:
            raise ValueError("candidate must contain fast and slow")
        fast, slow = candidate["fast"], candidate["slow"]
        if (isinstance(fast, bool) or not isinstance(fast, int) or
            isinstance(slow, bool) or not isinstance(slow, int) or fast < 2 or fast >= slow or slow > 150):
            raise ValueError("candidate periods are invalid")
        if record["family"] not in {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}:
            raise ValueError("candidate family is invalid")
        costs = record["costs_bps"]
        cost_keys = {"spread", "commission", "slippage", "swap"}
        if not isinstance(costs, dict) or set(costs) != cost_keys:
            raise ValueError("all four transaction costs are required")
        cost_total = 0.0
        for value in costs.values():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError("transaction costs must be finite and non-negative")
            cost_total += float(value)
        hold = record["hold_bars"]
        if isinstance(hold, bool) or not isinstance(hold, int) or hold < 1:
            raise ValueError("hold_bars must be a positive integer")
        folds = record["folds"]
        if not isinstance(folds, list) or len(folds) < 2:
            raise ValueError("at least two temporal fold boundaries are required")
        fold_by_id = {}
        previous_end = -1
        for fold in folds:
            if not isinstance(fold, dict):
                raise ValueError("fold boundary must be an object")
            fid = fold.get("fold")
            train_end = fold.get("train_end_index_exclusive")
            latest_origin = fold.get("latest_possible_train_signal_origin")
            latest_label_end = fold.get("latest_train_label_end_index")
            first_origin = fold.get("first_oos_signal_origin")
            start = fold.get("first_oos_entry_index")
            end = fold.get("test_end_index_exclusive")
            purge = fold.get("purge_gap_observations")
            if any(isinstance(v, bool) or not isinstance(v, int) for v in
                   (fid, train_end, latest_origin, latest_label_end, first_origin, start, end, purge)):
                raise ValueError("fold indices and purge gap must be integers")
            if (fid in fold_by_id or not (0 <= latest_origin <= latest_label_end < first_origin < start < end)
                or latest_origin != train_end - hold - 1
                or first_origin != train_end
                or latest_label_end != latest_origin + hold
                or first_origin - latest_origin - 1 != purge
                or purge < hold or start != first_origin + 1 or start <= previous_end):
                raise ValueError("fold boundaries overlap or do not satisfy the frozen purge gap")
            fold_by_id[fid] = fold
            previous_end = end
        observations = record["observations"]
        if not isinstance(observations, list) or not observations:
            raise ValueError("candidate OOS observations are required")
        seen = set()
        last_timestamp_epoch = None
        last_bar_index = -1
        for item in observations:
            if not isinstance(item, dict) or set(item) != {
                "fold", "bar_index", "timestamp", "gross_return_bps", "net_return_bps", "date_cluster"
            }:
                raise ValueError("candidate observation does not match the evidence contract")
            fid, index = item["fold"], item["bar_index"]
            fold = fold_by_id.get(fid)
            if fold is None or isinstance(index, bool) or not isinstance(index, int):
                raise ValueError("candidate observation references an unknown fold or invalid bar index")
            if not fold["first_oos_entry_index"] <= index <= fold["test_end_index_exclusive"] - hold:
                raise ValueError("candidate observation falls outside its OOS fold")
            timestamp = item["timestamp"]
            if not isinstance(timestamp, str) or not timestamp.strip():
                raise ValueError("candidate observation timestamp is required")
            try:
                parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
                    raise ValueError("candidate timestamps must be timezone-aware")
                timestamp_epoch = parsed_timestamp.timestamp()
            except (ValueError, OverflowError) as exc:
                raise ValueError("candidate timestamps must be valid timezone-aware ISO-8601 values") from exc
            if (last_timestamp_epoch is not None and timestamp_epoch <= last_timestamp_epoch) or index <= last_bar_index:
                raise ValueError("candidate observation timestamps and source bar indices must be strictly increasing")
            last_timestamp_epoch = timestamp_epoch
            last_bar_index = index
            expected_cluster = datetime.fromtimestamp(timestamp_epoch, timezone.utc).date().isoformat()
            if item["date_cluster"] != expected_cluster:
                raise ValueError("candidate date cluster must match the UTC observation date")
            key = (fid, index)
            if key in seen:
                raise ValueError("duplicate candidate observation")
            seen.add(key)
            gross, net = item["gross_return_bps"], item["net_return_bps"]
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in (gross, net)):
                raise ValueError("candidate returns must be finite numbers")
            if abs((float(gross) - cost_total) - float(net)) > 1e-6:
                raise ValueError("candidate gross/net returns do not reconcile to frozen costs")
            if not isinstance(item["date_cluster"], str) or not item["date_cluster"]:
                raise ValueError("candidate date cluster is required")
        if record["evaluation_status"] not in {"RESEARCH_PASS_PENDING_INDEPENDENT_REVIEW", "REJECTED_OR_INSUFFICIENT"}:
            raise ValueError("candidate evaluation status is invalid")
        return record

    def append(self, record: dict) -> dict:
        record = self.validate(record)
        encoded = _canonical(record)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        evidence_id = str(uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        try:
            with sqlite3.connect(self.path) as db:
                db.execute("INSERT INTO parameter_candidate_evidence VALUES(?,?,?,?,?,?)",
                           (evidence_id, created_at, record["grid_id"], record["hypothesis_id"], digest, encoded))
        except sqlite3.IntegrityError as exc:
            raise ValueError("candidate evidence already exists for this frozen hypothesis") from exc
        return {"evidence_id": evidence_id, "created_at": created_at,
                "evidence_sha256": digest, "record": record, "immutable": True,
                "status": "CANDIDATE_OOS_EVIDENCE_RESEARCH_ONLY",
                "confirmatory_status": "BLOCKED_PENDING_INDEPENDENT_METHOD_AND_FAMILY_REVIEW",
                "promotion": "FORBIDDEN", "signal_emission": "DISABLED"}

    def get(self, evidence_id: str) -> dict | None:
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("evidence_id must be a non-empty string")
        with sqlite3.connect(self.path) as db:
            row = db.execute("""SELECT evidence_id,created_at,grid_id,hypothesis_id,evidence_sha256,evidence_json
                FROM parameter_candidate_evidence WHERE evidence_id=?""",
                (evidence_id,)).fetchone()
        if row is None:
            return None
        try:
            record = self.validate(json.loads(row[5]))
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("candidate evidence ledger schema or JSON integrity failure") from exc
        if (record.get("grid_id") != row[2] or record.get("hypothesis_id") != row[3]
                or _digest(record) != row[4]):
            raise RuntimeError("candidate evidence ledger indexed metadata or digest mismatch")
        return {"evidence_id": row[0], "created_at": row[1],
                "evidence_sha256": row[4], "record": record, "immutable": True}

    def get_for_hypothesis(self, grid_id: str, hypothesis_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute("""SELECT evidence_id,created_at,grid_id,hypothesis_id,evidence_sha256,evidence_json
                FROM parameter_candidate_evidence WHERE grid_id=? AND hypothesis_id=?""",
                (grid_id, hypothesis_id)).fetchone()
        if row is None:
            return None
        try:
            record = self.validate(json.loads(row[5]))
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("candidate evidence ledger schema or JSON integrity failure") from exc
        if (record.get("grid_id") != row[2] or record.get("hypothesis_id") != row[3]
                or _digest(record) != row[4]):
            raise RuntimeError("candidate evidence ledger indexed metadata or digest mismatch")
        return {"evidence_id": row[0], "created_at": row[1],
                "evidence_sha256": row[4], "record": record, "immutable": True}

    def list_for_grid(self, grid_id: str) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute("""SELECT evidence_id,created_at,grid_id,hypothesis_id,evidence_sha256,evidence_json
                FROM parameter_candidate_evidence WHERE grid_id=? ORDER BY created_at""",
                (grid_id,)).fetchall()
        result = []
        for row in rows:
            try:
                record = self.validate(json.loads(row[5]))
            except (TypeError,ValueError,json.JSONDecodeError) as exc:
                raise RuntimeError("candidate evidence ledger schema or JSON integrity failure") from exc
            if (record.get("grid_id") != row[2] or record.get("hypothesis_id") != row[3]
                    or _digest(record) != row[4]):
                raise RuntimeError("candidate evidence ledger indexed metadata or digest mismatch")
            result.append({"evidence_id": row[0], "created_at": row[1],
                           "evidence_sha256": row[4], "record": record, "immutable": True})
        return result
