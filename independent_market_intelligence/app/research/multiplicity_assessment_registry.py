"""Append-only audit ledger for registered multiplicity assessments."""
from __future__ import annotations
import hashlib
import json
import math
import sqlite3

from app.research.multiple_testing import evaluate_preregistered_family
from datetime import datetime, timezone
from uuid import uuid4


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _digest(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class MultiplicityAssessmentRegistry:
    @staticmethod
    def _validate_payload(candidates, result, family_id, family_spec_sha256):
        if not isinstance(family_id,str) or not family_id.strip():
            raise ValueError("multiplicity assessment family ID is invalid")
        if (not isinstance(family_spec_sha256,str) or len(family_spec_sha256)!=64
                or any(char not in "0123456789abcdef" for char in family_spec_sha256)):
            raise ValueError("multiplicity assessment family digest is invalid")
        if not isinstance(candidates,list) or not candidates or not isinstance(result,dict):
            raise ValueError("multiplicity assessment candidates and result are required")
        expected={"hypothesis_id","evidence_sha256","scientific_assessment_id"}
        observed=[]
        by_hypothesis={}
        for candidate in candidates:
            if not isinstance(candidate,dict) or set(candidate) not in (expected,expected|{"p_value"}):
                raise ValueError("multiplicity candidate does not match the registered evidence contract")
            hypothesis=candidate.get("hypothesis_id")
            evidence_sha=candidate.get("evidence_sha256")
            assessment_id=candidate.get("scientific_assessment_id")
            if (not isinstance(hypothesis,str) or not hypothesis.strip()
                    or not isinstance(assessment_id,str) or not assessment_id.strip()
                    or not isinstance(evidence_sha,str) or len(evidence_sha)!=64
                    or any(char not in "0123456789abcdef" for char in evidence_sha)):
                raise ValueError("multiplicity candidate identity or evidence digest is invalid")
            if hypothesis in by_hypothesis:
                raise ValueError("multiplicity candidate hypotheses must be unique")
            if "p_value" in candidate:
                p=candidate["p_value"]
                if isinstance(p,bool) or not isinstance(p,(int,float)) or not math.isfinite(p) or not 0<=p<=1:
                    raise ValueError("multiplicity candidate p-value is invalid")
            by_hypothesis[hypothesis]=candidate
            observed.append(hypothesis)

        hypotheses=result.get("hypotheses")
        results=result.get("results")
        if (result.get("contract_version")!="imi-familywise-assessment-v1"
                or result.get("family_complete") is not True
                or result.get("promotion")!="FORBIDDEN"
                or result.get("signal_emission")!="DISABLED"
                or result.get("correction_method") not in {"holm","bonferroni","benjamini-hochberg"}
                or isinstance(result.get("family_alpha"),bool)
                or not isinstance(result.get("family_alpha"),(int,float))
                or not math.isfinite(result.get("family_alpha"))
                or not 0<result["family_alpha"]<0.5
                or not isinstance(hypotheses,list)
                or hypotheses!=sorted(set(hypotheses))
                or len(hypotheses)!=result.get("registered_family_size")
                or set(observed)!=set(hypotheses)
                or not isinstance(results,list) or len(results)!=len(hypotheses)):
            raise ValueError("multiplicity family result is incomplete or inconsistent")
        result_by_hypothesis={}
        for item in results:
            if not isinstance(item,dict) or set(item)!={
                "hypothesis_id","raw_p_value","adjusted_p_value",
                "reject_null_at_family_alpha","evidence_sha256",
            }:
                raise ValueError("multiplicity corrected result entry is invalid")
            hypothesis=item["hypothesis_id"]
            if hypothesis in result_by_hypothesis or hypothesis not in by_hypothesis:
                raise ValueError("multiplicity corrected result has a duplicate or unknown hypothesis")
            for key in ("raw_p_value","adjusted_p_value"):
                value=item[key]
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=1:
                    raise ValueError("multiplicity corrected p-value is invalid")
            if not isinstance(item["reject_null_at_family_alpha"],bool):
                raise ValueError("multiplicity rejection decision must be boolean")
            candidate=by_hypothesis[hypothesis]
            if item["evidence_sha256"]!=candidate["evidence_sha256"]:
                raise ValueError("multiplicity result evidence digest differs from its candidate")
            if "p_value" in candidate and item["raw_p_value"]!=candidate["p_value"]:
                raise ValueError("multiplicity result raw p-value differs from its candidate")
            if item["reject_null_at_family_alpha"] != (item["adjusted_p_value"]<=result["family_alpha"]):
                raise ValueError("multiplicity rejection decision does not match adjusted p-value and alpha")
            result_by_hypothesis[hypothesis]=item
        if set(result_by_hypothesis)!=set(hypotheses):
            raise ValueError("multiplicity result does not cover the complete hypothesis family")
        if result.get("family_preregistration_id") not in (None,family_id):
            raise ValueError("multiplicity result family ID wrapper mismatch")
        if result.get("family_preregistration_sha256") not in (None,family_spec_sha256):
            raise ValueError("multiplicity result family digest wrapper mismatch")
        if ("family_preregistration_id" in result) != ("family_preregistration_sha256" in result):
            raise ValueError("multiplicity result family wrapper must contain both ID and digest")
        if result.get("assessment_scope") not in (None,"RESEARCH_MULTIPLICITY_SCREEN_ONLY"):
            raise ValueError("multiplicity assessment scope must remain research-only")
        recomputed=evaluate_preregistered_family(
            [{
                "hypothesis_id":candidate["hypothesis_id"],
                "evidence_sha256":candidate["evidence_sha256"],
                "p_value":result_by_hypothesis[candidate["hypothesis_id"]]["raw_p_value"],
            } for candidate in candidates],
            method=result["correction_method"],
            alpha=result["family_alpha"],
            expected_family_ids=hypotheses,
        )
        if any(result.get(key)!=value for key,value in recomputed.items()):
            raise ValueError("multiplicity adjusted results do not reproduce from the registered raw p-values")
        result_digest=result.get("assessment_sha256")
        digest_payload=dict(result)
        digest_payload.pop("assessment_sha256",None)
        for key in ("family_preregistration_id","family_preregistration_sha256","assessment_scope"):
            digest_payload.pop(key,None)
        if not isinstance(result_digest,str) or _digest(digest_payload)!=result_digest:
            raise ValueError("multiplicity result inner digest integrity failure")

    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS multiplicity_assessments(
                assessment_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                family_id TEXT NOT NULL, family_spec_sha256 TEXT NOT NULL,
                input_sha256 TEXT NOT NULL, result_sha256 TEXT NOT NULL,
                input_json TEXT NOT NULL, result_json TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_multiplicity_assessment_family ON multiplicity_assessments(family_id, created_at)")
            db.execute("""CREATE TRIGGER IF NOT EXISTS multiplicity_assessments_no_update
                BEFORE UPDATE ON multiplicity_assessments
                BEGIN SELECT RAISE(ABORT, 'multiplicity assessment ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS multiplicity_assessments_no_delete
                BEFORE DELETE ON multiplicity_assessments
                BEGIN SELECT RAISE(ABORT, 'multiplicity assessment ledger is append-only'); END""")

    def append(self, family_id, family_spec_sha256, candidates, result):
        if not isinstance(family_id, str) or not family_id.strip() or len(family_id) > 128:
            raise ValueError("family preregistration ID must be a non-empty string of at most 128 characters")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError("assessment candidates must be a non-empty list")
        if not isinstance(result, dict):
            raise ValueError("assessment result must be an object")
        self._validate_payload(candidates,result,family_id,family_spec_sha256)
        for value in (family_spec_sha256,):
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value.lower()):
                raise ValueError("family preregistration digest must be SHA-256")
        family_spec_sha256 = family_spec_sha256.lower()
        input_json, result_json = _canonical(candidates), _canonical(result)
        input_digest, result_digest = _digest(candidates), _digest(result)
        assessment_id, created = str(uuid4()), datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO multiplicity_assessments VALUES(?,?,?,?,?,?,?,?)",
                (assessment_id, created, family_id, family_spec_sha256, input_digest,
                 result_digest, input_json, result_json))
        return {"assessment_id": assessment_id, "created_at": created,
                "family_id": family_id, "family_spec_sha256": family_spec_sha256,
                "input_sha256": input_digest, "result_sha256": result_digest,
                "result": result, "immutable": True}

    def get(self, assessment_id):
        if not isinstance(assessment_id, str) or not assessment_id.strip():
            raise ValueError("assessment ID must be a non-empty string")
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT assessment_id,created_at,family_id,family_spec_sha256,input_sha256,result_sha256,input_json,result_json FROM multiplicity_assessments WHERE assessment_id=?",
                (assessment_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            candidates, result = json.loads(row[6]), json.loads(row[7])
        except (TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError("multiplicity assessment ledger contains invalid JSON") from exc
        family_digest = row[3]
        if (not isinstance(family_digest, str) or len(family_digest) != 64 or
            any(char not in "0123456789abcdef" for char in family_digest)):
            raise RuntimeError("multiplicity assessment family digest integrity failure")
        if _digest(candidates) != row[4] or _digest(result) != row[5]:
            raise RuntimeError("multiplicity assessment ledger digest integrity failure")
        try:
            self._validate_payload(candidates,result,row[2],row[3])
        except (TypeError,ValueError) as exc:
            raise RuntimeError("multiplicity assessment schema or semantic integrity failure") from exc
        return {
            "assessment_id": row[0], "created_at": row[1], "family_id": row[2],
            "family_spec_sha256": row[3], "input_sha256": row[4],
            "result_sha256": row[5], "candidates": candidates, "result": result,
            "immutable": True,
        }

    def list(self, limit=100, family_id=None):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer in [1, 500]")
        with sqlite3.connect(self.path) as db:
            if family_id:
                rows = db.execute("SELECT assessment_id,created_at,family_id,family_spec_sha256,input_sha256,result_sha256,input_json,result_json FROM multiplicity_assessments WHERE family_id=? ORDER BY created_at DESC LIMIT ?", (family_id,limit)).fetchall()
            else:
                rows = db.execute("SELECT assessment_id,created_at,family_id,family_spec_sha256,input_sha256,result_sha256,input_json,result_json FROM multiplicity_assessments ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        items = []
        for row in rows:
            try:
                inputs, result = json.loads(row[6]), json.loads(row[7])
            except (TypeError, json.JSONDecodeError) as exc:
                raise RuntimeError("multiplicity assessment ledger contains invalid JSON") from exc
            family_digest = row[3]
            if (not isinstance(family_digest, str) or len(family_digest) != 64 or
                any(char not in "0123456789abcdef" for char in family_digest)):
                raise RuntimeError("multiplicity assessment family digest integrity failure")
            if _digest(inputs) != row[4] or _digest(result) != row[5]:
                raise RuntimeError("multiplicity assessment ledger digest integrity failure")
            try:
                self._validate_payload(inputs,result,row[2],row[3])
            except (TypeError,ValueError) as exc:
                raise RuntimeError("multiplicity assessment schema or semantic integrity failure") from exc
            items.append({"assessment_id":row[0],"created_at":row[1],"family_id":row[2],
                "family_spec_sha256":row[3],"input_sha256":row[4],"result_sha256":row[5],
                "result":result,"immutable":True})
        return items
