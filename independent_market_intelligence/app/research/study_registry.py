"""Append-only study preregistration and alpha-spending assessment ledger."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from app.research.multiple_testing import adjust_pvalues


class StudyRegistry:
    def __init__(self, path: str):
        self.path=path
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS study_preregistrations(
                study_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                study_name TEXT NOT NULL, hypothesis_count INTEGER NOT NULL,
                planned_looks INTEGER NOT NULL, familywise_alpha REAL NOT NULL,
                correction TEXT NOT NULL, assumptions_json TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS study_assessments(
                assessment_id TEXT PRIMARY KEY, study_id TEXT NOT NULL,
                look_number INTEGER NOT NULL, created_at TEXT NOT NULL,
                p_values_json TEXT NOT NULL, adjusted_p_values_json TEXT NOT NULL,
                result_json TEXT NOT NULL,
                UNIQUE(study_id,look_number),
                FOREIGN KEY(study_id) REFERENCES study_preregistrations(study_id))""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS study_preregistrations_no_update
                BEFORE UPDATE ON study_preregistrations
                BEGIN SELECT RAISE(ABORT, 'study preregistration ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS study_preregistrations_no_delete
                BEFORE DELETE ON study_preregistrations
                BEGIN SELECT RAISE(ABORT, 'study preregistration ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS study_assessments_no_update
                BEFORE UPDATE ON study_assessments
                BEGIN SELECT RAISE(ABORT, 'study assessment ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS study_assessments_no_delete
                BEFORE DELETE ON study_assessments
                BEGIN SELECT RAISE(ABORT, 'study assessment ledger is append-only'); END""")

    def preregister(self, *, study_name: str, hypothesis_count: int,
                    planned_looks: int, familywise_alpha: float=0.05,
                    correction: str="holm",
                    hypothesis_ids: list[str] | None=None) -> dict:
        name=study_name.strip() if isinstance(study_name,str) else ""
        if not 3<=len(name)<=120:
            raise ValueError("study_name must contain 3 to 120 characters")
        if not isinstance(hypothesis_count,int) or not 1<=hypothesis_count<=256:
            raise ValueError("hypothesis_count must be between 1 and 256")
        if not isinstance(planned_looks,int) or not 1<=planned_looks<=100:
            raise ValueError("planned_looks must be between 1 and 100")
        if not isinstance(familywise_alpha,(int,float)) or not 0<familywise_alpha<1:
            raise ValueError("familywise_alpha must be in (0, 1)")
        if hypothesis_ids is None:
            hypothesis_ids=[f"HYPOTHESIS-{index+1:03d}" for index in range(hypothesis_count)]
        if (len(hypothesis_ids)!=hypothesis_count or
            any(not isinstance(item,str) or not item.strip() or len(item)>120 for item in hypothesis_ids) or
            len(set(hypothesis_ids))!=len(hypothesis_ids)):
            raise ValueError("hypothesis_ids must be unique non-empty labels matching hypothesis_count")
        hypothesis_ids=[item.strip() for item in hypothesis_ids]
        correction=correction.lower()
        if correction not in {"holm","bonferroni"}:
            raise ValueError("correction must be holm or bonferroni")
        assumptions={"study_name":name,"hypothesis_count":hypothesis_count,
                     "planned_looks":planned_looks,"familywise_alpha":float(familywise_alpha),
                     "correction":correction,"hypothesis_ids":hypothesis_ids,
                     "look_alpha":float(familywise_alpha)/planned_looks}
        study_id=str(uuid4())
        created_at=datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("""INSERT INTO study_preregistrations
                VALUES(?,?,?,?,?,?,?,?)""",
                (study_id,created_at,name,hypothesis_count,planned_looks,
                 float(familywise_alpha),correction,
                 json.dumps(assumptions,sort_keys=True,separators=(",",":"))))
        return {"study_id":study_id,"created_at":created_at,
                "assumptions":assumptions,"immutable":True,
                "status":"PREREGISTERED_BUT_ASSESSMENT_BLOCKED_PENDING_EVIDENCE_BINDING",
                "assessment_api_enabled":False,
                "assessment_block_reason":"Caller-supplied p-values and adaptive parameter grids are not accepted."}

    def get(self, study_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row=db.execute("""SELECT study_id,created_at,assumptions_json
                FROM study_preregistrations WHERE study_id=?""",(study_id,)).fetchone()
        if row is None:return None
        return {"study_id":row[0],"created_at":row[1],"assumptions":json.loads(row[2])}

    def assess(self, study_id: str, *, look_number: int,
               p_values: list[float]) -> dict:
        study=self.get(study_id)
        if study is None:
            raise KeyError("study preregistration not found")
        assumptions=study["assumptions"]
        if not isinstance(look_number,int) or not 1<=look_number<=assumptions["planned_looks"]:
            raise ValueError("look_number is outside the preregistered look schedule")
        if len(p_values)!=assumptions["hypothesis_count"]:
            raise ValueError("p_values count must match preregistered hypothesis_count")
        adjusted=adjust_pvalues(p_values,assumptions["correction"])
        look_alpha=assumptions["look_alpha"]
        decisions=[value<=look_alpha for value in adjusted]
        created_at=datetime.now(timezone.utc).isoformat()
        assessment_id=str(uuid4())
        result={
            "assessment_id":assessment_id,"study_id":study_id,
            "hypothesis_results":[
                {"hypothesis_id":hypothesis_id,"raw_p_value":float(raw),
                 "adjusted_p_value":float(corrected),"reject_null":bool(reject)}
                for hypothesis_id,raw,corrected,reject in zip(
                    assumptions["hypothesis_ids"],p_values,adjusted,decisions)
            ],
            "look_number":look_number,"created_at":created_at,
            "raw_p_values":[float(value) for value in p_values],
            "adjusted_p_values":adjusted,"correction":assumptions["correction"],
            "familywise_alpha":assumptions["familywise_alpha"],
            "planned_looks":assumptions["planned_looks"],
            "look_alpha_after_bonferroni_spending":look_alpha,
            "reject_null_hypotheses":decisions,
            "any_rejections":any(decisions),
            "remaining_looks":assumptions["planned_looks"]-look_number,
            "note":"Append-only confirmatory screen; no model promotion or profitability claim.",
        }
        try:
            with sqlite3.connect(self.path) as db:
                db.execute("""INSERT INTO study_assessments
                    VALUES(?,?,?,?,?,?,?)""",
                    (assessment_id,study_id,look_number,created_at,
                     json.dumps(result["raw_p_values"]),
                     json.dumps(adjusted),json.dumps(result,sort_keys=True)))
        except sqlite3.IntegrityError as exc:
            raise ValueError("this preregistered look has already been assessed") from exc
        return result

    def list(self, limit: int=100) -> list[dict]:
        if not isinstance(limit,int) or not 1<=limit<=500:
            raise ValueError("limit must be between 1 and 500")
        with sqlite3.connect(self.path) as db:
            rows=db.execute("""SELECT p.study_id,p.created_at,p.assumptions_json,
                COUNT(a.assessment_id) FROM study_preregistrations p
                LEFT JOIN study_assessments a ON a.study_id=p.study_id
                GROUP BY p.study_id ORDER BY p.created_at DESC LIMIT ?""",(limit,)).fetchall()
        return [{"study_id":row[0],"created_at":row[1],
                 "assumptions":json.loads(row[2]),"assessment_count":row[3]}
                for row in rows]
