"""Append-only, content-addressed ledger for replayable sandbox OOS runs.

The ledger stores the complete bounded-DSL diagnostic report (including simulated
bar-level outcomes), not broker orders or live trade records. Every run is tied to
its registered invention, frozen snapshot checksum, compiled program digest, and,
when supplied, a verified preregistration reference.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


CONTRACT_VERSION = "imi-sandbox-oos-run-v1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class SandboxRunConflict(ValueError):
    """Raised when a content-addressed run ID is reused with different content."""


class SandboxRunRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS sandbox_oos_runs (
                    run_id TEXT PRIMARY KEY,
                    invention_id TEXT NOT NULL,
                    preregistration_id TEXT,
                    preregistration_sha256 TEXT,
                    snapshot_id TEXT NOT NULL,
                    snapshot_checksum_sha256 TEXT NOT NULL,
                    program_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_sandbox_oos_runs_invention "
                "ON sandbox_oos_runs(invention_id, created_at)"
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS sandbox_oos_runs_no_update
                BEFORE UPDATE ON sandbox_oos_runs
                BEGIN SELECT RAISE(ABORT, 'sandbox OOS run ledger is append-only'); END"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS sandbox_oos_runs_no_delete
                BEFORE DELETE ON sandbox_oos_runs
                BEGIN SELECT RAISE(ABORT, 'sandbox OOS run ledger is append-only'); END"""
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def canonical(value: dict[str, Any]) -> str:
        if not isinstance(value, dict):
            raise ValueError("sandbox run payload must be an object")
        try:
            return json.dumps(
                value, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("sandbox run payload must be finite canonical JSON") from exc

    @classmethod
    def _identity(cls, payload: dict[str, Any]) -> str:
        return hashlib.sha256(cls.canonical(payload).encode("utf-8")).hexdigest()

    @classmethod
    def _validate_payload(cls, payload: dict[str, Any]) -> None:
        if payload.get("contract_version") != CONTRACT_VERSION:
            raise ValueError("unsupported sandbox OOS run contract")
        invention_id = payload.get("invention_id")
        if not isinstance(invention_id, str) or not _SHA256.fullmatch(invention_id):
            raise ValueError("sandbox run invention_id must be a lowercase SHA-256 digest")
        report = payload.get("report")
        evidence = payload.get("evidence")
        if not isinstance(report, dict) or not isinstance(evidence, dict):
            raise ValueError("complete report and evidence objects are required")
        for field in ("snapshot_id", "snapshot_checksum_sha256", "program_sha256"):
            value = payload.get(field)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{field} is required")
        for field in ("snapshot_id", "snapshot_checksum_sha256", "program_sha256"):
            if report.get(field) != payload[field]:
                raise ValueError(f"report {field} does not match run reference")
            if evidence.get(field) != payload[field]:
                raise ValueError(f"evidence {field} does not match run reference")
        program=evidence.get("program")
        if not isinstance(program,dict):
            raise ValueError("compiled sandbox program evidence is required")
        program_digest=hashlib.sha256(cls.canonical(program).encode("utf-8")).hexdigest()
        if program_digest != payload["program_sha256"]:
            raise ValueError("compiled sandbox program digest does not match run reference")
        if report.get("trade_count") != len(report.get("trades",[])):
            raise ValueError("OOS trade count does not match the retained report observations")
        fold_trade_total=0
        for expected_fold, fold in enumerate(report.get("fold_summaries",[]), start=1):
            if not isinstance(fold,dict) or fold.get("fold") != expected_fold:
                raise ValueError("OOS fold boundaries must be complete and ordered")
            count=fold.get("trade_count")
            if isinstance(count,bool) or not isinstance(count,int) or count < 0:
                raise ValueError("OOS fold trade counts must be non-negative integers")
            fold_trade_total += count
        if fold_trade_total != len(report.get("trades",[])):
            raise ValueError("OOS fold trade counts do not reconcile to the retained report")
        if (evidence.get("fold_summaries") != report.get("fold_summaries")
                or evidence.get("oos_start_timestamp") != report.get("oos_start_timestamp")
                or evidence.get("oos_end_timestamp") != report.get("oos_end_timestamp")):
            raise ValueError("OOS fold boundaries and time range do not match evidence references")
        if report.get("invention_id") != invention_id:
            raise ValueError("report invention_id does not match run reference")
        if evidence.get("invention_id") != invention_id:
            raise ValueError("evidence invention_id does not match run reference")
        prereg_id = payload.get("preregistration_id")
        prereg_sha = payload.get("preregistration_sha256")
        if (prereg_id is None) != (prereg_sha is None):
            raise ValueError("preregistration ID and digest must be supplied together")
        if prereg_sha is not None and not _SHA256.fullmatch(prereg_sha):
            raise ValueError("preregistration digest must be a lowercase SHA-256 digest")
        if evidence.get("preregistration_id") != prereg_id:
            raise ValueError("evidence preregistration ID mismatch")
        if evidence.get("preregistration_sha256") != prereg_sha:
            raise ValueError("evidence preregistration digest mismatch")
        linkage_status = (
            "DECLARED_PENDING_INDEPENDENT_REVIEW" if prereg_id is not None
            else "UNLINKED_EXPLORATORY_NOT_ELIGIBLE"
        )
        for source_field in ("source_provider", "source_timestamp",
                             "source_license_ref", "provider_dataset_id"):
            value=evidence.get(source_field)
            if not isinstance(value,str) or not value.strip():
                raise ValueError(f"snapshot provenance field {source_field} is required")
        if (report.get("preregistration_id") != prereg_id
                or report.get("preregistration_sha256") != prereg_sha
                or report.get("preregistration_linkage_status") != linkage_status
                or evidence.get("preregistration_linkage_status") != linkage_status):
            raise ValueError("report and evidence preregistration linkage status mismatch")
        attestation_id=evidence.get("provenance_attestation_id")
        attestation_sha=evidence.get("provenance_attestation_sha256")
        if (attestation_id is None) != (attestation_sha is None):
            raise ValueError("provenance attestation ID and digest must be supplied together")
        if attestation_id is not None:
            if not isinstance(attestation_id,str) or not _SHA256.fullmatch(attestation_id):
                raise ValueError("provenance attestation ID must be a lowercase SHA-256 digest")
            if attestation_sha != attestation_id:
                raise ValueError("provenance attestation digest does not match its content-addressed ID")
        if prereg_id is not None and attestation_id is None:
            raise ValueError("preregistered sandbox runs require an independent provenance attestation")
        provenance_status=(
            "INDEPENDENT_ATTESTATION_VERIFIED_CLAIM_ONLY" if attestation_id is not None
            else "UNVERIFIED_NO_INDEPENDENT_ATTESTATION"
        )
        if (report.get("provenance_attestation_id") != attestation_id
                or report.get("provenance_attestation_sha256") != attestation_sha
                or report.get("provenance_attestation_status") != provenance_status
                or evidence.get("provenance_attestation_status") != provenance_status):
            raise ValueError("report and evidence provenance attestation linkage mismatch")
        folds = report.get("fold_summaries")
        if not isinstance(folds, list) or len(folds) != report.get("fold_count"):
            raise ValueError("complete OOS fold boundaries are required")
        if not isinstance(report.get("trades"), list):
            raise ValueError("complete OOS observation report is required")
        if report.get("promotion") != "FORBIDDEN" or report.get("signal_emission") != "DISABLED":
            raise ValueError("sandbox run cannot enable promotion or signal emission")

    def append(self, *, invention_id: str, report: dict[str, Any],
               evidence: dict[str, Any], preregistration_id: str | None = None,
               preregistration_sha256: str | None = None) -> dict[str, Any]:
        payload = {
            "contract_version": CONTRACT_VERSION,
            "invention_id": invention_id,
            "preregistration_id": preregistration_id,
            "preregistration_sha256": preregistration_sha256,
            "snapshot_id": report.get("snapshot_id") if isinstance(report, dict) else None,
            "snapshot_checksum_sha256": report.get("snapshot_checksum_sha256") if isinstance(report, dict) else None,
            "program_sha256": report.get("program_sha256") if isinstance(report, dict) else None,
            "report": report,
            "evidence": evidence,
        }
        self._validate_payload(payload)
        payload_json = self.canonical(payload)
        run_id = self._identity(payload)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT created_at,payload_json FROM sandbox_oos_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if existing is not None:
                if existing["payload_json"] != payload_json:
                    raise SandboxRunConflict("run_id already exists with different canonical content")
                return {
                    "run_id": run_id, "created_at": existing["created_at"],
                    "payload": payload, "idempotent_replay": True,
                    "integrity_status": "VERIFIED",
                }
            created_at = datetime.now(timezone.utc).isoformat()
            db.execute(
                """INSERT INTO sandbox_oos_runs
                (run_id,invention_id,preregistration_id,preregistration_sha256,
                 snapshot_id,snapshot_checksum_sha256,program_sha256,created_at,payload_json)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (run_id, invention_id, preregistration_id, preregistration_sha256,
                 payload["snapshot_id"], payload["snapshot_checksum_sha256"],
                 payload["program_sha256"], created_at, payload_json),
            )
        return {
            "run_id": run_id, "created_at": created_at,
            "payload": payload, "idempotent_replay": False,
            "integrity_status": "VERIFIED",
        }

    def get(self, run_id: str) -> dict[str, Any] | None:
        if not isinstance(run_id, str) or not _SHA256.fullmatch(run_id):
            raise ValueError("run_id must be a lowercase SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM sandbox_oos_runs WHERE run_id=?", (run_id,)
            ).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row["payload_json"])
            self._validate_payload(payload)
            observed = self._identity(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("sandbox OOS run ledger integrity verification failed") from exc
        indexed = {
            "invention_id": payload["invention_id"],
            "preregistration_id": payload["preregistration_id"],
            "preregistration_sha256": payload["preregistration_sha256"],
            "snapshot_id": payload["snapshot_id"],
            "snapshot_checksum_sha256": payload["snapshot_checksum_sha256"],
            "program_sha256": payload["program_sha256"],
        }
        if observed != row["run_id"] or observed != run_id or any(
            row[key] != value for key, value in indexed.items()
        ):
            raise RuntimeError("sandbox OOS run ledger digest or indexed metadata mismatch")
        return {
            "run_id": row["run_id"], "created_at": row["created_at"],
            "payload": payload, "integrity_status": "VERIFIED",
        }

    def list(self, invention_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(invention_id, str) or not _SHA256.fullmatch(invention_id):
            raise ValueError("invention_id must be a lowercase SHA-256 digest")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT run_id FROM sandbox_oos_runs WHERE invention_id=? "
                "ORDER BY created_at DESC LIMIT ?", (invention_id, limit)
            ).fetchall()
        result = []
        for row in rows:
            item = self.get(row["run_id"])
            if item is None:
                raise RuntimeError("sandbox OOS run disappeared during ledger read")
            result.append(item)
        return result
