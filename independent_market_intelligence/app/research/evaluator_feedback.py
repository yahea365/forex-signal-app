"""Append-only independent evaluator feedback ledger for research hypotheses."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from app.research.tool_invention import FEATURES, FAMILIES, SESSIONS

VERDICTS = {
    "ACCEPT_FOR_SHADOW_REVIEW", "REVISE", "REJECT", "INSUFFICIENT_EVIDENCE",
}
MISSING_EVIDENCE = {
    "OOS_SAMPLE", "UNTOUCHED_HOLDOUT", "SPREAD_HISTORY", "COMMISSION_MODEL",
    "SLIPPAGE_MODEL", "SWAP_MODEL", "DXY_SNAPSHOT", "SOURCE_LICENSE_REVIEW",
    "CALIBRATION_EVIDENCE", "TEMPORAL_STABILITY", "MULTIPLE_TESTING_CORRECTION",
    "INDEPENDENT_REVIEW",
}
ACCEPT_STATUS = "QUALIFIED_FOR_INDEPENDENT_SHADOW_REVIEW"


class EvaluatorFeedbackStore:
    """Immutable, content-addressed feedback. Reviewer claims remain caller attestations."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS evaluator_feedback(
                feedback_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_feedback_tool ON evaluator_feedback(json_extract(record_json,'$.tool_id'))")

    @staticmethod
    def normalize(record: dict) -> dict:
        if not isinstance(record, dict):
            raise ValueError("feedback record must be an object")
        required = ("evaluator_id", "independence_attestation", "tool_id",
                    "need_id", "evaluation_id", "snapshot_id", "verdict", "rationale")
        if any(not isinstance(record.get(key), str) or not record[key].strip() for key in required):
            raise ValueError("evaluator, independence attestation, tool, need, evaluation, snapshot, verdict and rationale are required")
        attestation = record["independence_attestation"].strip()
        if len(attestation) < 40 or len(attestation) > 2000:
            raise ValueError("independence_attestation must contain 40 to 2000 characters")
        rationale = record["rationale"].strip()
        if not 20 <= len(rationale) <= 4000:
            raise ValueError("rationale must contain 20 to 4000 characters")
        verdict = record["verdict"].strip().upper()
        if verdict not in VERDICTS:
            raise ValueError("unsupported evaluator verdict")
        context = record.get("context")
        if not isinstance(context, dict):
            raise ValueError("evaluator feedback requires a context object")
        family = str(context.get("family") or "").upper()
        symbol = str(context.get("symbol") or "").upper()
        session = str(context.get("session") or "").upper()
        if family not in FAMILIES or symbol not in {"EURUSD", "GBPUSD", "USDJPY"} or session not in SESSIONS:
            raise ValueError("feedback context has an unsupported family, symbol or session")
        normalized_context = {
            "family": family, "symbol": symbol, "session": session,
            "market_regime": str(context.get("market_regime") or "UNKNOWN").upper(),
            "timeframe": str(context.get("timeframe") or "UNKNOWN").upper(),
        }
        features = record.get("required_features", [])
        missing = record.get("missing_evidence", [])
        if not isinstance(features, list) or len(features) > 9:
            raise ValueError("required_features must be a list of at most 9 features")
        features = sorted({str(item).upper() for item in features})
        if set(features) - FEATURES:
            raise ValueError("required_features contains an unsupported feature")
        if not isinstance(missing, list) or len(missing) > 12:
            raise ValueError("missing_evidence must be a list of at most 12 evidence types")
        missing = sorted({str(item).upper() for item in missing})
        if set(missing) - MISSING_EVIDENCE:
            raise ValueError("missing_evidence contains an unsupported evidence type")
        tqi_status = str(record.get("tqi_status") or "").strip().upper()
        if verdict == "ACCEPT_FOR_SHADOW_REVIEW":
            if tqi_status != ACCEPT_STATUS:
                raise ValueError("ACCEPT_FOR_SHADOW_REVIEW requires a qualifying TQI status")
            if missing:
                raise ValueError("accepted feedback cannot declare missing evidence")
        if verdict == "REVISE" and not features and not missing:
            raise ValueError("REVISE requires explicit feature changes or missing evidence")
        if verdict == "INSUFFICIENT_EVIDENCE" and not missing:
            raise ValueError("INSUFFICIENT_EVIDENCE requires explicit missing_evidence")
        if verdict == "REJECT" and not rationale:
            raise ValueError("REJECT requires a rationale")
        feedback_id = str(record.get("feedback_id") or uuid4()).strip()
        if not 1 <= len(feedback_id) <= 128:
            raise ValueError("feedback_id must contain 1 to 128 characters")
        return {
            "feedback_id": feedback_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "evaluator_id": record["evaluator_id"].strip(),
            "reviewer_role": "INDEPENDENT_EVALUATOR",
            "independence_attestation": attestation,
            "tool_id": record["tool_id"].strip(),
            "need_id": record["need_id"].strip(),
            "evaluation_id": record["evaluation_id"].strip(),
            "snapshot_id": record["snapshot_id"].strip(),
            "context": normalized_context,
            "verdict": verdict,
            "rationale": rationale,
            "required_features": features,
            "missing_evidence": missing,
            "tqi_status": tqi_status or None,
            "parent_tool_id": record["parent_tool_id"].strip() if isinstance(record.get("parent_tool_id"), str) and record["parent_tool_id"].strip() else record["tool_id"].strip(),
            "next_action": {
                "ACCEPT_FOR_SHADOW_REVIEW": "QUEUE_INDEPENDENT_SHADOW_REVIEW_ONLY",
                "REVISE": "CREATE_BOUNDED_CHILD_HYPOTHESIS_IF_NEW_FINGERPRINT_IS_POSSIBLE",
                "REJECT": "LOG_REJECTION_AND_BLOCK_DUPLICATE_REINVENTION",
                "INSUFFICIENT_EVIDENCE": "REQUEST_MISSING_EVIDENCE_NO_INVENTION",
            }[verdict],
            "operational_promotion": "DISABLED",
            "signal_delivery": "DISABLED",
            "trade_execution": "DISABLED",
        }

    def add(self, record: dict) -> dict:
        normalized = self.normalize(record)
        # Exclude created_at from identity so a retry with the same feedback_id and
        # exact content remains idempotent.
        identity_record = {key: value for key, value in normalized.items() if key != "created_at"}
        canonical = json.dumps(identity_record, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False)
        digest = sha256(canonical.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.path) as db:
            existing = db.execute(
                "SELECT content_sha256,record_json FROM evaluator_feedback WHERE feedback_id=?",
                (normalized["feedback_id"],),
            ).fetchone()
            if existing:
                if existing[0] != digest:
                    raise ValueError("feedback_id already exists with different immutable content")
                return {"feedback_id": normalized["feedback_id"],
                        "content_sha256": digest, "status": "ALREADY_RECORDED"}
            db.execute("INSERT INTO evaluator_feedback VALUES(?,?,?,?)",
                       (normalized["feedback_id"], normalized["created_at"], digest,
                        json.dumps(normalized, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False, allow_nan=False)))
        return {"feedback_id": normalized["feedback_id"],
                "content_sha256": digest, "status": "RECORDED_IMMUTABLY",
                "verdict": normalized["verdict"], "next_action": normalized["next_action"]}

    def get(self, feedback_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT content_sha256,record_json FROM evaluator_feedback WHERE feedback_id=?",
                (feedback_id,),
            ).fetchone()
        if not row:
            return None
        record = json.loads(row[1])
        identity_record = {key: value for key, value in record.items() if key != "created_at"}
        canonical = json.dumps(identity_record, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False)
        if sha256(canonical.encode("utf-8")).hexdigest() != row[0]:
            raise RuntimeError("evaluator feedback checksum verification failed")
        return record

    def list(self, limit: int = 1000) -> list[dict]:
        bounded = min(max(int(limit), 1), 5000)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT feedback_id FROM evaluator_feedback ORDER BY created_at DESC LIMIT ?",
                (bounded,),
            ).fetchall()
        return [self.get(row[0]) for row in rows]

    def rejected_tool_ids(self) -> set[str]:
        return {
            record["tool_id"] for record in self.list(5000)
            if record and record.get("verdict") == "REJECT"
        }
