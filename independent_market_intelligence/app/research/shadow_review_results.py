"""Immutable second-stage independent review records for shadow-qualified hypotheses."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from app.research.tool_invention import FEATURES

REVIEW_VERDICTS = {
    "VERIFIED_FOR_EXTENDED_SHADOW", "REVISE", "REJECT", "INSUFFICIENT_EVIDENCE",
}
REQUIRED_CHECKS = {
    "reproduced_frozen_oos", "source_and_license_verified", "costs_verified",
    "calibration_verified", "temporal_stability_verified",
    "multiple_testing_reviewed", "leakage_and_overlap_checked",
}


class ShadowReviewResults:
    """Append-only independent review ledger. A positive result is not production approval."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS shadow_review_results(
                review_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL
            )""")

    @staticmethod
    def normalize(record: dict, queue_item: dict) -> dict:
        if not isinstance(record, dict) or not isinstance(queue_item, dict):
            raise ValueError("review record and queued shadow candidate are required")
        required = ("reviewer_id", "independence_attestation", "verdict", "rationale")
        if any(not isinstance(record.get(key), str) or not record[key].strip() for key in required):
            raise ValueError("reviewer identity, independence attestation, verdict and rationale are required")
        attestation = record["independence_attestation"].strip()
        rationale = record["rationale"].strip()
        if not 40 <= len(attestation) <= 2000:
            raise ValueError("independence_attestation must contain 40 to 2000 characters")
        if not 20 <= len(rationale) <= 4000:
            raise ValueError("rationale must contain 20 to 4000 characters")
        verdict = record["verdict"].strip().upper()
        if verdict not in REVIEW_VERDICTS:
            raise ValueError("unsupported shadow review verdict")
        checks = record.get("checks")
        if not isinstance(checks, dict) or set(checks) != REQUIRED_CHECKS:
            raise ValueError("checks must contain every required independent-review check exactly once")
        if any(type(value) is not bool for value in checks.values()):
            raise ValueError("every independent-review check must be boolean")
        missing = record.get("missing_evidence", [])
        if not isinstance(missing, list) or len(missing) > 20:
            raise ValueError("missing_evidence must be a list of at most 20 items")
        if any(not isinstance(item, str) or not item.strip() for item in missing):
            raise ValueError("missing_evidence items must be non-empty strings")
        missing = sorted({item.strip().upper() for item in missing})
        required_features = record.get("required_features", [])
        if not isinstance(required_features, list) or len(required_features) > 9:
            raise ValueError("required_features must be a list of at most 9 features")
        required_features = sorted({str(item).upper() for item in required_features})
        if set(required_features) - FEATURES:
            raise ValueError("required_features contains unsupported feature names")
        if verdict == "REVISE" and not required_features and not missing:
            raise ValueError("REVISE requires typed feature changes or explicit missing evidence")
        if verdict == "VERIFIED_FOR_EXTENDED_SHADOW":
            if not all(checks.values()) or missing:
                raise ValueError("verified review requires every independent check to pass and no missing evidence")
        if verdict == "INSUFFICIENT_EVIDENCE" and not missing:
            raise ValueError("INSUFFICIENT_EVIDENCE requires explicit missing_evidence")
        for key in ("feedback_id", "tool_id", "comparison_id", "snapshot_id"):
            if not isinstance(queue_item.get(key), str) or not queue_item[key]:
                raise ValueError("queued shadow item is missing immutable " + key)
        for key in ("feedback_id", "tool_id", "comparison_id", "snapshot_id"):
            if record.get(key) != queue_item[key]:
                raise ValueError(key + " does not match the queued shadow candidate")
        review_id = str(record.get("review_id") or uuid4()).strip()
        if not 1 <= len(review_id) <= 128:
            raise ValueError("review_id must contain 1 to 128 characters")
        return {
            "review_id": review_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "feedback_id": queue_item["feedback_id"],
            "tool_id": queue_item["tool_id"],
            "comparison_id": queue_item["comparison_id"],
            "snapshot_id": queue_item["snapshot_id"],
            "reviewer_id": record["reviewer_id"].strip(),
            "reviewer_role": "INDEPENDENT_SHADOW_REVIEWER",
            "independence_attestation": attestation,
            "verdict": verdict,
            "rationale": rationale,
            "checks": {key: checks[key] for key in sorted(REQUIRED_CHECKS)},
            "missing_evidence": missing,
            "required_features": required_features,
            "result_status": {
                "VERIFIED_FOR_EXTENDED_SHADOW": "INDEPENDENT_REVIEW_VERIFIED_EXTENDED_SHADOW_ONLY",
                "REVISE": "RETURN_TO_INVENTOR_FOR_RESEARCH_REVISION",
                "REJECT": "REJECTED_BY_INDEPENDENT_SHADOW_REVIEW",
                "INSUFFICIENT_EVIDENCE": "BLOCKED_PENDING_MISSING_EVIDENCE",
            }[verdict],
            "reviewer_independence": "CALLER_ATTESTED_NOT_INDEPENDENTLY_AUTHENTICATED",
            "extended_shadow_execution": "NOT_AUTHORIZED_BY_THIS_RECORD",
            "operational_promotion": "DISABLED",
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        }

    def add(self, record: dict, queue_item: dict) -> dict:
        normalized = self.normalize(record, queue_item)
        identity = {key: value for key, value in normalized.items() if key != "created_at"}
        canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False)
        digest = sha256(canonical.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.path) as db:
            existing = db.execute(
                "SELECT content_sha256 FROM shadow_review_results WHERE review_id=?",
                (normalized["review_id"],),
            ).fetchone()
            if existing:
                if existing[0] != digest:
                    raise ValueError("review_id already exists with different immutable content")
                return {"review_id": normalized["review_id"], "content_sha256": digest,
                        "status": "ALREADY_RECORDED"}
            db.execute("INSERT INTO shadow_review_results VALUES(?,?,?,?)", (
                normalized["review_id"], normalized["created_at"], digest,
                json.dumps(normalized, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False),
            ))
        return {"review_id": normalized["review_id"], "content_sha256": digest,
                "status": "RECORDED_IMMUTABLY", "result_status": normalized["result_status"],
                "operational_promotion": "DISABLED"}

    def get(self, review_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT content_sha256,record_json FROM shadow_review_results WHERE review_id=?",
                (review_id,),
            ).fetchone()
        if not row:
            return None
        record = json.loads(row[1])
        identity = {key: value for key, value in record.items() if key != "created_at"}
        canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False)
        if sha256(canonical.encode("utf-8")).hexdigest() != row[0]:
            raise RuntimeError("shadow review checksum verification failed")
        return record

    def list(self, limit: int = 1000, feedback_id: str | None = None) -> list[dict]:
        bounded = min(max(int(limit), 1), 5000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT review_id FROM shadow_review_results ORDER BY created_at DESC LIMIT ?",
                (5000 if feedback_id else bounded,),
            ).fetchall()
        records = [self.get(row[0]) for row in rows]
        if feedback_id:
            records = [item for item in records if item and item.get("feedback_id") == feedback_id]
        return records[:bounded]

    def count(self) -> int:
        with sqlite3.connect(self.path) as db:
            return int(db.execute("SELECT COUNT(*) FROM shadow_review_results").fetchone()[0])
