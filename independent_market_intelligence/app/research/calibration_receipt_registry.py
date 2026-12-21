"""Immutable, replayable receipts for descriptive OOS probability-calibration audits.

A receipt is not a calibration certificate, model approval, or signal authorization.
The registry stores the observation rows needed to reproduce its diagnostic report.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.research.probability_calibration import evaluate_probability_calibration


FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}


class CalibrationReceiptError(ValueError):
    """Invalid or ineligible calibration receipt request."""


class CalibrationHoldoutReuseError(CalibrationReceiptError):
    """A holdout identifier was already consumed by a different evaluation."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class CalibrationReceiptRegistry:
    """Append-only SQLite registry with full observation replay and integrity checks."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS calibration_receipts(
                receipt_id TEXT PRIMARY KEY,
                holdout_id TEXT NOT NULL UNIQUE,
                content_sha256 TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                receipt_json TEXT NOT NULL,
                receipt_sha256 TEXT NOT NULL
            )""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS calibration_receipts_no_update
                BEFORE UPDATE ON calibration_receipts
                BEGIN SELECT RAISE(ABORT, 'calibration receipt registry is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS calibration_receipts_no_delete
                BEFORE DELETE ON calibration_receipts
                BEGIN SELECT RAISE(ABORT, 'calibration receipt registry is append-only'); END""")

    def append(
        self,
        *,
        observations: list[dict[str, Any]],
        model_id: str,
        model_version: str,
        family: str,
        symbol: str,
        session: str,
        holdout_id: str,
        preregistration_id: str,
        dataset_sha256: str,
        bins: int = 10,
    ) -> dict[str, Any]:
        """Create a receipt only when the descriptive OOS sample gate is met."""
        for value, name in (
            (model_id, "model_id"), (model_version, "model_version"),
            (symbol, "symbol"), (session, "session"),
            (holdout_id, "holdout_id"), (preregistration_id, "preregistration_id"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise CalibrationReceiptError(f"{name} is required")
        normalized_family = family.strip().upper() if isinstance(family, str) else ""
        if normalized_family not in FAMILIES:
            raise CalibrationReceiptError("family must be one of the four research families")
        if not isinstance(dataset_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", dataset_sha256):
            raise CalibrationReceiptError("dataset_sha256 must be a lowercase SHA-256 digest")

        stored_observations = json.loads(_canonical(observations))
        try:
            report = evaluate_probability_calibration(
                stored_observations, model_id=model_id.strip(),
                model_version=model_version.strip(), bins=bins,
            )
        except (TypeError, ValueError) as exc:
            raise CalibrationReceiptError(str(exc)) from exc
        if report["evidence_status"] != "DESCRIPTIVE_OOS_CALIBRATION_EVIDENCE_REQUIRES_INDEPENDENT_REPLICATION":
            raise CalibrationReceiptError("insufficient OOS evidence; no calibration receipt is issued")
        if report["calibration_status"] != "NOT_CERTIFIED" or report["model_promotion"] != "FORBIDDEN":
            raise CalibrationReceiptError("calibration receipt cannot certify or promote a model")

        content = {
            "holdout_id": holdout_id.strip(),
            "preregistration_id": preregistration_id.strip(),
            "dataset_sha256": dataset_sha256,
            "observations_sha256": _sha256(stored_observations),
            "model_id": model_id.strip(),
            "model_version": model_version.strip(),
            "family": normalized_family,
            "symbol": symbol.strip().upper(),
            "session": session.strip().upper(),
            "bins": bins,
        }
        content_digest = _sha256(content)
        existing_receipt_id = None
        receipt_id = None
        with sqlite3.connect(self.path, timeout=30) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT receipt_id,content_sha256 FROM calibration_receipts WHERE holdout_id=?",
                (holdout_id.strip(),),
            ).fetchone()
            if existing:
                if existing[1] != content_digest:
                    raise CalibrationHoldoutReuseError("holdout_id already used by a different calibration evaluation")
                existing_receipt_id = existing[0]
            else:
                same_content = db.execute(
                    "SELECT receipt_id FROM calibration_receipts WHERE content_sha256=?",
                    (content_digest,),
                ).fetchone()
                if same_content:
                    existing_receipt_id = same_content[0]
                else:
                    receipt_id = f"IMI-CAL-RECEIPT-{uuid4()}"
                    created_at = datetime.now(timezone.utc).isoformat()
                    payload = {
                        "receipt_id": receipt_id,
                        "created_at": created_at,
                        "content": content,
                        "content_sha256": content_digest,
                        "observations": stored_observations,
                        "report": report,
                        "receipt_status": "DESCRIPTIVE_OOS_RECEIPT_NOT_CERTIFIED",
                        "independent_replication": "REQUIRED",
                        "independent_reviewer": "NOT_RECORDED",
                        "model_promotion": "FORBIDDEN",
                        "signal_authorization": "DISABLED",
                        "trading": "DISABLED",
                    }
                    encoded = _canonical(payload)
                    receipt_digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
                    db.execute(
                        "INSERT INTO calibration_receipts(receipt_id,holdout_id,content_sha256,created_at,receipt_json,receipt_sha256) VALUES(?,?,?,?,?,?)",
                        (receipt_id, holdout_id.strip(), content_digest, created_at, encoded, receipt_digest),
                    )
        return self.get(existing_receipt_id or receipt_id)

    def get(self, receipt_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT receipt_id,holdout_id,content_sha256,created_at,receipt_json,receipt_sha256 "
                "FROM calibration_receipts WHERE receipt_id=?",
                (receipt_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row[4])
            actual_receipt_digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
            actual_content_digest = _sha256(payload["content"])
            actual_observations_digest = _sha256(payload["observations"])
            replayed_report = evaluate_probability_calibration(
                payload["observations"],
                model_id=payload["content"]["model_id"],
                model_version=payload["content"]["model_version"],
                bins=payload["content"]["bins"],
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("calibration receipt contains invalid or unreplayable content") from exc
        if (
            payload.get("receipt_id") != row[0]
            or payload.get("created_at") != row[3]
            or payload.get("content_sha256") != row[2]
            or actual_content_digest != row[2]
            or payload["content"].get("holdout_id") != row[1]
            or payload["content"].get("observations_sha256") != actual_observations_digest
            or actual_receipt_digest != row[5]
            or _sha256(payload.get("report")) != _sha256(replayed_report)
            or payload.get("receipt_status") != "DESCRIPTIVE_OOS_RECEIPT_NOT_CERTIFIED"
            or payload.get("model_promotion") != "FORBIDDEN"
            or payload.get("signal_authorization") != "DISABLED"
        ):
            raise RuntimeError("calibration receipt integrity or replay verification failed")
        return payload

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        bounded = min(max(int(limit), 1), 500)
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT receipt_id FROM calibration_receipts ORDER BY created_at DESC LIMIT ?",
                (bounded,),
            ).fetchall()
        return [self.get(row[0]) for row in rows]

    def verify(self) -> dict[str, Any]:
        with sqlite3.connect(self.path) as db:
            ids = [row[0] for row in db.execute(
                "SELECT receipt_id FROM calibration_receipts ORDER BY created_at"
            ).fetchall()]
        for receipt_id in ids:
            self.get(receipt_id)
        return {
            "valid": True,
            "registry_id": "IMI-CALIBRATION-RECEIPT-REGISTRY-001",
            "receipts_verified": len(ids),
            "certification": "NONE",
            "model_promotion": "FORBIDDEN",
            "signal_authorization": "DISABLED",
        }
