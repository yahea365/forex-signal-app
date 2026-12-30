from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STAGES = (
    "INTAKE", "SPECIFICATION", "ARCHITECTURE", "IMPLEMENTATION",
    "INDEPENDENT_REVIEW", "TESTING", "CHIEF_APPROVAL",
    "READY_FOR_MERGE", "BLOCKED",
)
ROLE_STAGE = {
    ("INTAKE", "SPECIFICATION"): "project_manager",
    ("SPECIFICATION", "ARCHITECTURE"): "architect",
    ("ARCHITECTURE", "IMPLEMENTATION"): "chief",
    ("IMPLEMENTATION", "INDEPENDENT_REVIEW"): "executor",
    ("INDEPENDENT_REVIEW", "TESTING"): "engineering_reviewer",
    ("TESTING", "CHIEF_APPROVAL"): "quality_assurance",
    ("CHIEF_APPROVAL", "READY_FOR_MERGE"): "chief",\n    ("CHIEF_APPROVAL", "IMPLEMENTATION"): "chief",
}
ROLE_NAMES = {
    "project_manager": "Bounded Factory Orchestrator",
    "architect": "ChatGPT",
    "executor": "Bounded Factory Executor",
    "engineering_reviewer": "Independent Engineering Reviewer",
    "market_reviewer": "Paused (Qwen)",
    "quality_assurance": "Independent QA",
    "chief": "Chief",
}
ROLE_MARKERS = {
    "project_manager": {"IMI_CMD: FACTORY_TASK_SPECIFY"},
    "architect": {"IMI_CMD: FACTORY_TASK_ARCHITECT"},
    "executor": {"IMI_CMD: FACTORY_TASK_EXECUTE"},
    "engineering_reviewer": {"IMI_CMD: FACTORY_TASK_ENGINEERING_REVIEW"},
    "quality_assurance": {"IMI_CMD: FACTORY_TASK_QA"},
}
OWNER = "yahea365"
REPOSITORY = "yahea365/forex-signal-app"


class FactoryError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=15000")
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tasks (
      id TEXT PRIMARY KEY,
      request_id TEXT,
      title TEXT NOT NULL,
      goal TEXT NOT NULL,
      scope TEXT NOT NULL CHECK(scope='IMI_ONLY'),
      stage TEXT NOT NULL,
      owner_role TEXT NOT NULL,
      executor TEXT,
      implementation_sha TEXT,
      evidence_json TEXT NOT NULL DEFAULT '{}',
      version INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      task_id TEXT NOT NULL REFERENCES tasks(id),
      actor TEXT NOT NULL,
      role TEXT NOT NULL,
      action TEXT NOT NULL,
      details_json TEXT NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS approvals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      task_id TEXT NOT NULL REFERENCES tasks(id),
      approver TEXT NOT NULL,
      decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT')),
      evidence_sha TEXT NOT NULL,
      approval_ref TEXT NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TRIGGER IF NOT EXISTS audit_no_update
      BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
    CREATE TRIGGER IF NOT EXISTS audit_no_delete
      BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
    CREATE TRIGGER IF NOT EXISTS approvals_no_update
      BEFORE UPDATE ON approvals BEGIN SELECT RAISE(ABORT,'approvals are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS approvals_no_delete
      BEFORE DELETE ON approvals BEGIN SELECT RAISE(ABORT,'approvals are append-only'); END;
    """)
    columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
    if "request_id" not in columns:
        db.execute("ALTER TABLE tasks ADD COLUMN request_id TEXT")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS tasks_request_id_unique ON tasks(request_id) WHERE request_id IS NOT NULL")
    db.commit()
    return db


def _chief_context() -> bool:
    # Production workflow sets these from GitHub's authenticated event context.
    # Local CLI callers cannot claim Chief authority by passing --by chief.
    if os.environ.get("GITHUB_REPOSITORY") != REPOSITORY:
        return False
    if os.environ.get("GITHUB_ACTOR") != OWNER:
        return False
    if os.environ.get("IMI_FACTORY_CHIEF_APPROVAL") != "OWNER_EVENT_VERIFIED":
        return False
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return False
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
        actor = (event.get("sender") or {}).get("login")
        event_name = os.environ.get("GITHUB_EVENT_NAME")
        if actor != OWNER:
            return False
        if event_name == "issue_comment":
            issue_owner = ((event.get("issue") or {}).get("user") or {}).get("login")
            comment_actor = ((event.get("comment") or {}).get("user") or {}).get("login")
            return issue_owner == OWNER and comment_actor == OWNER
        if event_name == "push":
            marker = ((event.get("head_commit") or {}).get("message") or "").strip()
            ref = event.get("ref")
            return ref == "refs/heads/imi/popebot-qwen-workbench" and marker in {
                "IMI_CMD: FACTORY_CHIEF_APPROVE_IMPLEMENTATION",
                "IMI_CMD: FACTORY_CHIEF_APPROVE_RELEASE",
                "IMI_CMD: FACTORY_CHIEF_REBIND_IMPLEMENTATION",\n                "IMI_CMD: FACTORY_CHIEF_APPROVE_NEXT_WORK_PACKAGE",
            }
        return False
    except Exception:
        return False


def _role_context(role: str) -> bool:
    """Bind non-Chief roles to a specific authenticated runner operation."""
    if role not in ROLE_MARKERS:
        return False
    if os.environ.get("IMI_FACTORY_ROLE_CONTEXT") != role:
        return False
    if os.environ.get("GITHUB_REPOSITORY") != REPOSITORY or os.environ.get("GITHUB_ACTOR") != OWNER:
        return False
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return False
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
        if (event.get("sender") or {}).get("login") != OWNER:
            return False
        event_name = os.environ.get("GITHUB_EVENT_NAME")
        if event_name == "push":
            marker = ((event.get("head_commit") or {}).get("message") or "").strip()
        elif event_name == "issue_comment":
            marker = ((event.get("comment") or {}).get("body") or "").strip()
        else:
            return False
        return marker in ROLE_MARKERS[role]
    except Exception:
        return False


def create_task(db_path: str | Path, title: str, goal: str, actor: str = "IMI Gateway", request_id: str | None = None) -> str:
    if not title.strip() or not goal.strip():
        raise FactoryError("title and goal are required")
    if request_id is not None and (not request_id.strip() or len(request_id) > 80):
        raise FactoryError("invalid request_id")
    task_id = uuid.uuid4().hex[:12]
    now = utc_now()
    with connect(db_path) as db:
        if request_id:
            existing = db.execute("SELECT id FROM tasks WHERE request_id=?", (request_id,)).fetchone()
            if existing is not None:
                return str(existing["id"])
        db.execute(
            "INSERT INTO tasks(id,request_id,title,goal,scope,stage,owner_role,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (task_id, request_id, title.strip(), goal.strip(), "IMI_ONLY", "INTAKE", "project_manager", now, now),
        )
        _audit(db, task_id, actor, "gateway_intake", "TASK_CREATED", {"scope": "IMI_ONLY", "request_id": request_id})
    return task_id


def _audit(db: sqlite3.Connection, task_id: str, actor: str, role: str, action: str, details: dict[str, Any]) -> None:
    db.execute(
        "INSERT INTO audit(task_id,actor,role,action,details_json,created_at) VALUES(?,?,?,?,?,?)",
        (task_id, actor, role, action, json.dumps(details, sort_keys=True), utc_now()),
    )


def transition_task(
    db_path: str | Path,
    task_id: str,
    target: str,
    role: str,
    actor: str,
    evidence: dict[str, Any],
    expected_version: int | None = None,
) -> int:
    if target not in STAGES or not isinstance(evidence, dict):
        raise FactoryError("invalid target stage or evidence")
    if role not in ROLE_NAMES:
        raise FactoryError("unknown role")
    if actor != ROLE_NAMES[role]:
        raise FactoryError("actor identity does not match the authorized role")
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise FactoryError("task not found")
        if expected_version is not None and row["version"] != expected_version:
            raise FactoryError("stale task version; reload before retry")
        current = row["stage"]
        if target == "BLOCKED":
            if role not in {"project_manager", "architect", "engineering_reviewer", "quality_assurance", "chief"}:
                raise FactoryError("role cannot block tasks")
            if role == "chief":
                if not _chief_context():
                    raise FactoryError("Chief identity is not authenticated by the owner event")
            elif not _role_context(role):
                raise FactoryError("role identity is not authenticated by the allowlisted runner event")
        elif current == "BLOCKED":
            if target not in {"INTAKE", "SPECIFICATION", "ARCHITECTURE", "IMPLEMENTATION", "INDEPENDENT_REVIEW", "TESTING", "CHIEF_APPROVAL"}:
                raise FactoryError("invalid unblock target")
            if role != "chief" or not _chief_context():
                raise FactoryError("unblocking requires authenticated Chief owner event")
            if not evidence.get("reason"):
                raise FactoryError("unblocking requires a reason")
        else:
            required = ROLE_STAGE.get((current, target))
            if required is None or required != role:
                raise FactoryError(f"forbidden transition: {current} -> {target} for {role}")
            if role == "chief":
                if not _chief_context():
                    raise FactoryError("Chief identity is not authenticated by the owner event")
            elif not _role_context(role):
                raise FactoryError("role identity is not authenticated by the allowlisted runner event")
        if target == "IMPLEMENTATION":
            if current == "CHIEF_APPROVAL":
                previous_qa_sha = evidence.get("previous_qa_sha")
                work_package_id = evidence.get("work_package_id")
                criteria = evidence.get("acceptance_criteria")
                if evidence.get("chief_decision") != "APPROVE_NEXT_WORK_PACKAGE":
                    raise FactoryError("next work package requires an explicit Chief checkpoint decision")
                if previous_qa_sha != row["implementation_sha"]:
                    raise FactoryError("next work package approval must bind to the exact previously QA-approved SHA")
                if not isinstance(work_package_id, str) or not re.fullmatch(r"WP-[A-Z0-9-]{3,48}", work_package_id):
                    raise FactoryError("a bounded work_package_id is required")
                if not isinstance(criteria, list) or not criteria or len(criteria) > 20 or any(not isinstance(x, str) or not x.strip() for x in criteria):
                    raise FactoryError("next work package acceptance criteria are required")
                if not evidence.get("approval_ref") or not evidence.get("reason"):
                    raise FactoryError("Chief work package approval requires a reason and approval_ref")
            else:
                architecture_sha = evidence.get("architecture_sha")
                if not isinstance(architecture_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", architecture_sha):
                    raise FactoryError("Chief implementation approval requires a full 40-character architecture SHA")
                if not evidence.get("approval_ref"):
                    raise FactoryError("Chief implementation approval requires an approval_ref")
        if target == "INDEPENDENT_REVIEW":
            impl_sha = evidence.get("implementation_sha")
            if not isinstance(impl_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", impl_sha):
                raise FactoryError("a full 40-character implementation SHA is required")
            db.execute("UPDATE tasks SET implementation_sha=? WHERE id=?", (impl_sha, task_id))
        if target == "TESTING":
            if evidence.get("reviewed_sha") != row["implementation_sha"]:
                raise FactoryError("independent engineering review must bind to the exact implementation SHA")
            if not evidence.get("reviewer") or evidence.get("reviewer") == row["executor"]:
                raise FactoryError("independent reviewer must differ from executor")
            if evidence.get("review_status") not in {"PASS", "PASS_WITH_NOTES"}:
                raise FactoryError("independent engineering review did not pass")
        if target == "CHIEF_APPROVAL":
            if evidence.get("tested_sha") != row["implementation_sha"] or evidence.get("qa_status") != "PASS":
                raise FactoryError("QA must pass on the exact implementation SHA")
            if evidence.get("reviewed_sha") != row["implementation_sha"] or evidence.get("review_status") not in {"PASS", "PASS_WITH_NOTES"}:
                raise FactoryError("independent engineering review must pass on the exact implementation SHA before Chief approval")
            if not evidence.get("reviewer") or evidence.get("reviewer") == row["executor"]:
                raise FactoryError("independent reviewer must differ from executor")
            if not evidence.get("test_run_url"):
                raise FactoryError("QA run evidence URL is required")
        if target == "READY_FOR_MERGE":
            if evidence.get("chief_decision") != "APPROVE" or not evidence.get("approval_ref"):
                raise FactoryError("explicit Chief approval reference is required")
            if evidence.get("reviewed_sha") != row["implementation_sha"] or evidence.get("tested_sha") != row["implementation_sha"] or evidence.get("qa_status") != "PASS":
                raise FactoryError("review and QA evidence must match the implementation SHA")
            if evidence.get("review_status") not in {"PASS", "PASS_WITH_NOTES"} or not evidence.get("reviewer") or evidence.get("reviewer") == row["executor"]:
                raise FactoryError("valid independent review evidence is required for Chief release approval")
            db.execute(
                "INSERT INTO approvals(task_id,approver,decision,evidence_sha,approval_ref,created_at) VALUES(?,?,?,?,?,?)",
                (task_id, actor, "APPROVE", row["implementation_sha"] or "", str(evidence["approval_ref"]), utc_now()),
            )
        next_version = row["version"] + 1
        executor = row["executor"]
        if role == "executor" and target == "INDEPENDENT_REVIEW":
            executor = actor
        cursor = db.execute(
            "UPDATE tasks SET stage=?,executor=?,evidence_json=?,version=?,updated_at=? WHERE id=? AND version=?",
            (target, executor, json.dumps(evidence, sort_keys=True), next_version, utc_now(), task_id, row["version"]),
        )
        if cursor.rowcount != 1:
            raise FactoryError("concurrent task update detected")
        _audit(db, task_id, actor, role, "STAGE_CHANGED", {"from": current, "to": target, "evidence": evidence})
        return next_version



def rebind_implementation_sha(
    db_path: str | Path,
    task_id: str,
    expected_old_sha: str,
    new_sha: str,
    reason: str,
    approval_ref: str,
    corrected_goal: str | None = None,
) -> int:
    """Correct implementation identity and its stale gate description under Chief audit."""
    for value, label in ((expected_old_sha, "expected_old_sha"), (new_sha, "new_sha")):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
            raise FactoryError(f"{label} must be a full Git tree SHA")
    if expected_old_sha == new_sha:
        raise FactoryError("new implementation SHA must differ from the current SHA")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
        raise FactoryError("a bounded correction reason is required")
    if not isinstance(approval_ref, str) or not approval_ref.strip() or len(approval_ref) > 500:
        raise FactoryError("a Chief approval reference is required")
    if corrected_goal is not None and (not isinstance(corrected_goal, str) or not corrected_goal.strip() or len(corrected_goal) > 2000):
        raise FactoryError("corrected_goal must be non-empty and at most 2000 characters")
    if not _chief_context():
        raise FactoryError("implementation SHA correction requires an authenticated Chief owner event")
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise FactoryError("task not found")
        if row["stage"] != "INDEPENDENT_REVIEW":
            raise FactoryError("implementation SHA can only be corrected before independent review completes")
        if row["implementation_sha"] != expected_old_sha:
            raise FactoryError("current implementation SHA does not match the Chief correction manifest")
        evidence = json.loads(row["evidence_json"])
        evidence["implementation_sha_correction"] = {
            "previous_sha": expected_old_sha,
            "corrected_sha": new_sha,
            "reason": reason.strip(),
            "approval_ref": approval_ref.strip(),
        }
        if corrected_goal is not None:
            evidence["goal_correction"] = {
                "reason": "Remove superseded Qwen-required gate; align task record with approved non-Qwen specification.",
                "approval_ref": approval_ref.strip(),
            }
        next_version = row["version"] + 1
        if corrected_goal is None:
            db.execute(
                "UPDATE tasks SET implementation_sha=?,evidence_json=?,version=?,updated_at=? WHERE id=? AND version=?",
                (new_sha, json.dumps(evidence, sort_keys=True), next_version, utc_now(), task_id, row["version"]),
            )
        else:
            db.execute(
                "UPDATE tasks SET implementation_sha=?,goal=?,evidence_json=?,version=?,updated_at=? WHERE id=? AND version=?",
                (new_sha, corrected_goal.strip(), json.dumps(evidence, sort_keys=True), next_version, utc_now(), task_id, row["version"]),
            )
        _audit(db, task_id, "Chief", "chief", "IMPLEMENTATION_SHA_REBOUND", {
            "previous_sha": expected_old_sha,
            "corrected_sha": new_sha,
            "reason": reason.strip(),
            "approval_ref": approval_ref.strip(),
            "goal_corrected": corrected_goal is not None,
        })
        return next_version


def get_task(db_path: str | Path, task_id: str) -> dict[str, Any]:
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise FactoryError("task not found")
        result = dict(row)
        result["evidence"] = json.loads(result.pop("evidence_json"))
        return result


def get_task_by_request_id(db_path: str | Path, request_id: str) -> dict[str, Any]:
    with connect(db_path) as db:
        row = db.execute("SELECT id FROM tasks WHERE request_id=?", (request_id,)).fetchone()
        if row is None:
            raise FactoryError("task request_id not found")
        task_id = str(row["id"])
    return get_task(db_path, task_id)


def list_tasks(db_path: str | Path) -> list[dict[str, Any]]:
    with connect(db_path) as db:
        return [dict(row) for row in db.execute("SELECT id,title,stage,owner_role,version,updated_at FROM tasks ORDER BY created_at")]


def audit_count(db_path: str | Path, task_id: str) -> int:
    with connect(db_path) as db:
        return int(db.execute("SELECT COUNT(*) FROM audit WHERE task_id=?", (task_id,)).fetchone()[0])


def init_db(db_path: str | Path) -> None:
    with connect(db_path):
        pass
