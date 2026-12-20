"""Append-only content-addressed ledger for final scientific chain evaluations."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.research.final_chain_evaluator import CONTRACT_VERSION, canonical_json


class FinalChainEvaluationRegistry:
    def __init__(self, path: str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS final_chain_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    references_sha256 TEXT NOT NULL,
                    evaluation_sha256 TEXT NOT NULL,
                    references_json TEXT NOT NULL,
                    evaluation_json TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS final_chain_evaluations_no_update
                BEFORE UPDATE ON final_chain_evaluations
                BEGIN SELECT RAISE(ABORT, 'final chain evaluation ledger is append-only'); END"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS final_chain_evaluations_no_delete
                BEFORE DELETE ON final_chain_evaluations
                BEGIN SELECT RAISE(ABORT, 'final chain evaluation ledger is append-only'); END"""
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
    def _sha(value: Any) -> str:
        return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()

    @classmethod
    def _identity(cls, references: dict[str, Any], evaluation: dict[str, Any]) -> str:
        return cls._sha({
            "contract_version": CONTRACT_VERSION,
            "references": references,
            "evaluation": evaluation,
        })

    @staticmethod
    def _validate(references: dict[str, Any], evaluation: dict[str, Any]) -> None:
        if not isinstance(references, dict) or not isinstance(evaluation, dict):
            raise ValueError("final chain references and evaluation must be objects")
        allowed_reference_keys = {
            "invention_id","preregistration_id","snapshot_id","sandbox_run_id",
            "parameter_grid_id","candidate_evidence_id","multiplicity_family_id",
            "multiplicity_assessment_id","scientific_assessment_id",
            "mathematical_receipt_id","provenance_attestation_id","independent_review_id",
        }
        required_reference_keys = {
            "invention_id","preregistration_id","snapshot_id","sandbox_run_id",
        }
        if (set(references)-allowed_reference_keys
                or not required_reference_keys.issubset(references)
                or any(not isinstance(key,str) or not key for key in references)
                or any(value is not None and (not isinstance(value,str) or not value.strip())
                       for value in references.values())):
            raise ValueError("final chain references do not match the versioned reference contract")
        if evaluation.get("contract_version") != CONTRACT_VERSION:
            raise ValueError("unsupported final chain evaluation contract")
        implementation=evaluation.get("method_implementation_binding")
        required_implementation_keys={"status","relation","method_id","method_sha256","program_sha256","invention_assessment_id","independent_equivalence_verified"}
        if (not isinstance(implementation,dict)
                or set(implementation)!=required_implementation_keys
                or implementation.get("status") not in {"UNBOUND","DECLARED_PENDING_INDEPENDENT_REVIEW"}
                or implementation.get("independent_equivalence_verified") is not False):
            raise ValueError("method implementation binding must remain explicitly unverified pending independent review")
        if implementation["status"]=="DECLARED_PENDING_INDEPENDENT_REVIEW":
            method_digest=implementation.get("method_sha256")
            program_digest=implementation.get("program_sha256")
            if (implementation.get("relation") not in {"DIRECT_IMPLEMENTATION","FORMALIZATION","RESEARCH_VARIANT"}
                    or not isinstance(implementation.get("method_id"),str)
                    or not implementation["method_id"].strip()
                    or not isinstance(method_digest,str) or len(method_digest)!=64
                    or any(char not in "0123456789abcdef" for char in method_digest)
                    or not isinstance(program_digest,str) or len(program_digest)!=64
                    or any(char not in "0123456789abcdef" for char in program_digest)):
                raise ValueError("declared method implementation binding requires frozen method and sandbox program SHA-256 identities")
        manifest=evaluation.get("timestamp_manifest")
        if not isinstance(manifest,dict) or set(manifest)!={"contract_version","entries","manifest_sha256"}:
            raise ValueError("final chain timestamp manifest is missing or malformed")
        if manifest.get("contract_version")!="imi-final-chain-timestamp-manifest-v1" or not isinstance(manifest.get("entries"),list):
            raise ValueError("unsupported final chain timestamp manifest contract")
        entries=manifest["entries"]
        seen=set()
        for entry in entries:
            if not isinstance(entry,dict) or set(entry)!={"role","record_id","created_at","event_time","content_digest"}:
                raise ValueError("final chain timestamp manifest entry is malformed")
            if (not isinstance(entry["role"],str) or not entry["role"]
                    or not isinstance(entry["record_id"],str) or not entry["record_id"]
                    or (entry["created_at"] is not None and not isinstance(entry["created_at"],str))
                    or (entry["event_time"] is not None and not isinstance(entry["event_time"],str))
                    or (entry["content_digest"] is not None and not isinstance(entry["content_digest"],str))):
                raise ValueError("final chain timestamp manifest entry values are invalid")
            identity=(entry["role"],entry["record_id"])
            if identity in seen:
                raise ValueError("final chain timestamp manifest contains duplicate references")
            seen.add(identity)
        manifest_payload={"contract_version":manifest["contract_version"],"entries":entries}
        if FinalChainEvaluationRegistry._sha(manifest_payload)!=manifest.get("manifest_sha256"):
            raise ValueError("final chain timestamp manifest digest mismatch")
        gates = evaluation.get("gates")
        required_gates = {
            "mathematical_validity", "statistical_validity",
            "oos_information_validity", "temporal_validity",
            "economic_validity", "independent_review",
        }
        if not isinstance(gates, dict) or set(gates) != required_gates:
            raise ValueError("final chain evaluation must contain all five scientific gates and independent review")
        if evaluation.get("promotion") != "FORBIDDEN" or evaluation.get("signal_emission") != "DISABLED":
            raise ValueError("final chain evaluation cannot enable promotion or signal emission")
        if evaluation.get("overall_status") not in {"PASS", "BLOCKED"}:
            raise ValueError("final chain overall status must be PASS or BLOCKED")
        if evaluation.get("references") != references:
            raise ValueError("evaluation references do not match registry references")
        for gate in gates.values():
            if (not isinstance(gate,dict)
                    or set(gate)!={"status","reasons","evidence"}
                    or gate.get("status") not in {"PASS","FAIL","BLOCKED","LEGACY"}
                    or not isinstance(gate.get("reasons"),list)
                    or any(not isinstance(reason,str) or not reason.strip() for reason in gate["reasons"])
                    or not isinstance(gate.get("evidence"),dict)):
                raise ValueError("every final chain gate requires a versioned status, reasons list and evidence object")
            if gate["status"]=="PASS" and gate["reasons"]:
                raise ValueError("a PASS gate cannot contain blocking reasons")
            if gate["status"]!="PASS" and not gate["reasons"]:
                raise ValueError("a non-PASS gate must explain its blocking or legacy status")
        global_reasons = evaluation.get("global_reasons", [])
        if (not isinstance(global_reasons,list)
                or any(not isinstance(reason,str) or not reason.strip() for reason in global_reasons)):
            raise ValueError("final chain global reasons must be a list of non-empty strings")
        all_gates_pass = all(gate["status"] == "PASS" for gate in gates.values())
        if evaluation.get("overall_status") == "BLOCKED" and all_gates_pass and not global_reasons:
            raise ValueError("overall BLOCKED requires at least one blocked gate or global blocker")
        if evaluation.get("overall_status") == "PASS" and (
            any(gate["status"] != "PASS" for gate in gates.values())
            or evaluation.get("global_reasons")
        ):
            raise ValueError("overall PASS requires every scientific and review gate to PASS without global blockers")
        if (evaluation.get("overall_status")=="PASS"
                and implementation.get("independent_equivalence_verified") is not True):
            raise ValueError("overall PASS requires independently verified method-to-program equivalence")

        manifest_by_identity={(entry["role"],entry["record_id"]):entry for entry in entries}
        def aware_timestamp(value):
            if not isinstance(value,str) or not value:
                return False
            try:
                parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
                return parsed.tzinfo is not None and parsed.utcoffset() is not None
            except (TypeError,ValueError,OverflowError):
                return False

        def require_manifest_entry(role,record_id,require_event_time=False):
            if not isinstance(record_id,str) or not record_id:
                raise ValueError(f"{role} PASS gate requires a non-empty source reference")
            entry=manifest_by_identity.get((role,record_id))
            if entry is None:
                raise ValueError(f"{role} PASS gate requires its timestamp-manifest entry")
            if (not isinstance(entry.get("content_digest"),str)
                    or len(entry["content_digest"])!=64
                    or any(char not in "0123456789abcdef" for char in entry["content_digest"])):
                raise ValueError(f"{role} PASS gate requires a SHA-256 content digest")
            if not aware_timestamp(entry.get("created_at")):
                raise ValueError(f"{role} PASS gate requires a timezone-aware creation timestamp")
            if require_event_time and not aware_timestamp(entry.get("event_time")):
                raise ValueError(f"{role} PASS gate requires a timezone-aware signed event timestamp")
            return entry

        if gates["mathematical_validity"]["status"] == "PASS":
            require_manifest_entry("mathematical_receipt",references.get("mathematical_receipt_id"))
        if gates["statistical_validity"]["status"] == "PASS":
            for role,key in (
                ("parameter_grid","parameter_grid_id"),
                ("candidate_evidence","candidate_evidence_id"),
                ("multiplicity_family","multiplicity_family_id"),
                ("multiplicity_assessment","multiplicity_assessment_id"),
                ("scientific_assessment","scientific_assessment_id"),
            ):
                require_manifest_entry(role,references.get(key))
            statistical_evidence=gates["statistical_validity"].get("evidence",{})
            hypotheses=statistical_evidence.get("hypothesis_ids")
            family_size=statistical_evidence.get("family_size")
            if (not isinstance(hypotheses,list) or not hypotheses
                    or len(hypotheses)!=len(set(hypotheses))
                    or not isinstance(family_size,int) or isinstance(family_size,bool)
                    or family_size!=len(hypotheses)):
                raise ValueError("statistical PASS gate requires an explicit complete hypothesis list")
            for hypothesis in hypotheses:
                for role in ("multiplicity_member_assessment","multiplicity_member_evidence","multiplicity_member_grid"):
                    require_manifest_entry(f"{role}:{hypothesis}",
                        next((entry["record_id"] for entry in entries
                              if entry["role"]==f"{role}:{hypothesis}"),None))
        if gates["oos_information_validity"]["status"] == "PASS":
            require_manifest_entry("source_snapshot",references.get("snapshot_id"))
            require_manifest_entry("sandbox_oos_run",references.get("sandbox_run_id"))
            require_manifest_entry("candidate_evidence",references.get("candidate_evidence_id"))
            require_manifest_entry("source_provenance_attestation",
                references.get("provenance_attestation_id"),require_event_time=True)
            content_entries=[entry for entry in entries if entry["role"]=="provenance_content_verification"]
            if len(content_entries)!=1:
                raise ValueError("OOS PASS gate requires one verified source-license content receipt")
            require_manifest_entry("provenance_content_verification",content_entries[0]["record_id"])
        if gates["economic_validity"]["status"] == "PASS":
            require_manifest_entry("scientific_preregistration",references.get("preregistration_id"))
            require_manifest_entry("sandbox_oos_run",references.get("sandbox_run_id"))
        if gates["independent_review"]["status"] == "PASS":
            require_manifest_entry("independent_review",references.get("independent_review_id"),require_event_time=True)
            for role in ("reviewer_credential_content_verification","review_evidence_content_verification"):
                content_entries=[entry for entry in entries if entry["role"]==role]
                if len(content_entries)!=1:
                    raise ValueError(f"independent-review PASS gate requires one {role} receipt")
                require_manifest_entry(role,content_entries[0]["record_id"])

        if gates["temporal_validity"]["status"] == "PASS":
            temporal_roles=(
                ("multiplicity_family","multiplicity_family_id"),
                ("scientific_preregistration","preregistration_id"),
                ("source_snapshot","snapshot_id"),
                ("parameter_grid","parameter_grid_id"),
                ("candidate_evidence","candidate_evidence_id"),
                ("sandbox_oos_run","sandbox_run_id"),
                ("scientific_assessment","scientific_assessment_id"),
                ("multiplicity_assessment","multiplicity_assessment_id"),
                ("mathematical_receipt","mathematical_receipt_id"),
                ("source_provenance_attestation","provenance_attestation_id"),
            )
            for role,key in temporal_roles:
                require_manifest_entry(role,references.get(key),require_event_time=(role=="source_provenance_attestation"))
            provenance_content_entries=[entry for entry in entries if entry["role"]=="provenance_content_verification"]
            if len(provenance_content_entries)!=1:
                raise ValueError("temporal PASS gate requires a timestamped source-license content verification receipt")
            require_manifest_entry("provenance_content_verification",provenance_content_entries[0]["record_id"])
            if references.get("independent_review_id") is not None:
                require_manifest_entry("independent_review",references["independent_review_id"],require_event_time=True)
                for role in ("reviewer_credential_content_verification","review_evidence_content_verification"):
                    content_entries=[entry for entry in entries if entry["role"]==role]
                    if len(content_entries)!=1:
                        raise ValueError(f"temporal PASS gate requires a timestamped {role} receipt")
                    require_manifest_entry(role,content_entries[0]["record_id"])
            for entry in entries:
                if entry["role"]!="invention" and not aware_timestamp(entry.get("created_at")):
                    raise ValueError("temporal PASS gate requires timezone-aware timestamps for every manifest record")
            for role in ("multiplicity_member_assessment","multiplicity_member_evidence","multiplicity_member_grid"):
                if not any(entry["role"].startswith(role+":") for entry in entries):
                    raise ValueError("temporal PASS gate requires complete timestamped multiplicity member references")

    def append(self, references: dict[str, Any], evaluation: dict[str, Any]) -> dict[str, Any]:
        self._validate(references, evaluation)
        references_json = canonical_json(references)
        evaluation_json = canonical_json(evaluation)
        references_sha256 = hashlib.sha256(references_json.encode("utf-8")).hexdigest()
        evaluation_sha256 = hashlib.sha256(evaluation_json.encode("utf-8")).hexdigest()
        evaluation_id = self._identity(references, evaluation)
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM final_chain_evaluations WHERE evaluation_id=?",
                (evaluation_id,),
            ).fetchone()
            if existing is not None:
                if (existing["references_json"] != references_json
                        or existing["evaluation_json"] != evaluation_json):
                    raise RuntimeError("final chain evaluation content-address conflict")
                return self._decode(existing, idempotent_replay=True)
            db.execute(
                """INSERT INTO final_chain_evaluations
                (evaluation_id,created_at,references_sha256,evaluation_sha256,
                 references_json,evaluation_json) VALUES (?,?,?,?,?,?)""",
                (evaluation_id, created_at, references_sha256, evaluation_sha256,
                 references_json, evaluation_json),
            )
            row = db.execute(
                "SELECT * FROM final_chain_evaluations WHERE evaluation_id=?",
                (evaluation_id,),
            ).fetchone()
            return self._decode(row, idempotent_replay=False)

    def _decode(self, row: sqlite3.Row, idempotent_replay: bool = False) -> dict[str, Any]:
        try:
            references = json.loads(row["references_json"])
            evaluation = json.loads(row["evaluation_json"])
            references_digest = self._sha(references)
            evaluation_digest = self._sha(evaluation)
            observed_id = self._identity(references, evaluation)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("final chain evaluation integrity verification failed") from exc
        if (
            references_digest != row["references_sha256"]
            or evaluation_digest != row["evaluation_sha256"]
            or observed_id != row["evaluation_id"]
        ):
            raise RuntimeError("final chain evaluation digest or identity mismatch")
        try:
            self._validate(references, evaluation)
        except (TypeError, ValueError) as exc:
            raise RuntimeError("final chain evaluation integrity verification failed") from exc
        return {
            "evaluation_id": row["evaluation_id"],
            "created_at": row["created_at"],
            "references_sha256": row["references_sha256"],
            "evaluation_sha256": row["evaluation_sha256"],
            "references": references,
            "evaluation": evaluation,
            "integrity_status": "VERIFIED",
            "timestamp_manifest_integrity": "VERIFIED",
            "immutable": True,
            "idempotent_replay": idempotent_replay,
        }

    def get(self, evaluation_id: str) -> dict[str, Any] | None:
        if not isinstance(evaluation_id, str) or len(evaluation_id) != 64:
            raise ValueError("evaluation_id must be a SHA-256 digest")
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM final_chain_evaluations WHERE evaluation_id=?",
                (evaluation_id,),
            ).fetchone()
        return None if row is None else self._decode(row)

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM final_chain_evaluations ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._decode(row) for row in rows]
