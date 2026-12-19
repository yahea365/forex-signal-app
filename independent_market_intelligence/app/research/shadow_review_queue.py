"""Append-only queue for independent review of TQI-qualified research hypotheses."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3


QUALIFIED = "QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW"


class ShadowReviewQueue:
    """Queue only frozen, independently TQI-qualified candidates; never promotes them."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS shadow_review_queue(
                feedback_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL
            )""")

    @staticmethod
    def normalize(feedback: dict, protocol: dict, evaluation: dict) -> dict:
        if not isinstance(feedback, dict) or feedback.get("verdict") != "ACCEPT_FOR_SHADOW_REVIEW":
            raise ValueError("only accepted evaluator feedback can enter the shadow review queue")
        if not isinstance(protocol, dict) or not isinstance(evaluation, dict):
            raise ValueError("frozen comparison protocol and evaluation are required")
        if evaluation.get("status") != QUALIFIED:
            raise ValueError("comparison is not qualified for independent shadow review")
        candidate = protocol.get("candidate_spec")
        if not isinstance(candidate, dict) or candidate.get("tool_id") != feedback.get("tool_id"):
            raise ValueError("candidate identity does not match evaluator feedback")
        if protocol.get("snapshot_id") != feedback.get("snapshot_id"):
            raise ValueError("snapshot identity does not match evaluator feedback")
        comparison_id = protocol.get("comparison_id") or feedback.get("evaluation_id")
        feedback_id = feedback.get("feedback_id")
        if not isinstance(feedback_id, str) or not feedback_id.strip():
            raise ValueError("feedback_id is required")
        if not isinstance(comparison_id, str) or not comparison_id.strip():
            raise ValueError("immutable comparison reference is required")
        return {
            "feedback_id": feedback_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "queue_status": "AWAITING_INDEPENDENT_SHADOW_REVIEW",
            "tool_id": feedback["tool_id"],
            "need_id": feedback["need_id"],
            "evaluation_id": feedback["evaluation_id"],
            "comparison_id": comparison_id,
            "snapshot_id": feedback["snapshot_id"],
            "context": feedback["context"],
            "tqi_status": evaluation["status"],
            "tqi_score": evaluation.get("tqi_score"),
            "candidate_spec": candidate,
            "reviewer_independence": "CALLER_ATTESTED_NOT_INDEPENDENTLY_VERIFIED",
            "review_scope": [
                "reproduce frozen OOS evidence",
                "verify source and license provenance",
                "inspect costs, calibration, temporal stability and multiplicity",
                "confirm no leakage and no overlap",
            ],
            "automatic_shadow_execution": "DISABLED",
            "operational_promotion": "DISABLED",
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        }

    def enqueue(self, feedback: dict, protocol: dict, evaluation: dict) -> dict:
        record = self.normalize(feedback, protocol, evaluation)
        identity = {key: value for key, value in record.items() if key != "created_at"}
        canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False)
        digest = sha256(canonical.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.path) as db:
            existing = db.execute(
                "SELECT content_sha256 FROM shadow_review_queue WHERE feedback_id=?",
                (record["feedback_id"],),
            ).fetchone()
            if existing:
                if existing[0] != digest:
                    raise ValueError("feedback_id already has a different immutable shadow-review item")
                return {"feedback_id": record["feedback_id"], "content_sha256": digest,
                        "status": "ALREADY_QUEUED"}
            db.execute("INSERT INTO shadow_review_queue VALUES(?,?,?,?)", (
                record["feedback_id"], record["created_at"], digest,
                json.dumps(record, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False),
            ))
        return {"feedback_id": record["feedback_id"], "content_sha256": digest,
                "status": "QUEUED_FOR_INDEPENDENT_SHADOW_REVIEW",
                "automatic_execution": "DISABLED", "promotion": "DISABLED"}

    def list(self, limit: int = 1000) -> list[dict]:
        bounded = min(max(int(limit), 1), 5000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT content_sha256,record_json FROM shadow_review_queue ORDER BY created_at DESC LIMIT ?",
                (bounded,),
            ).fetchall()
        output = []
        for digest, raw in rows:
            record = json.loads(raw)
            identity = {key: value for key, value in record.items() if key != "created_at"}
            canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False)
            if sha256(canonical.encode("utf-8")).hexdigest() != digest:
                raise RuntimeError("shadow-review queue checksum verification failed")
            output.append(record)
        return output

    def count(self) -> int:
        with sqlite3.connect(self.path) as db:
            return int(db.execute("SELECT COUNT(*) FROM shadow_review_queue").fetchone()[0])
