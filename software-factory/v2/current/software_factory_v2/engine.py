from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

STAGES = (
    "INTAKE", "SPECIFICATION", "ARCHITECTURE", "IMPLEMENTATION",
    "INDEPENDENT_REVIEW", "TESTING", "CHIEF_APPROVAL",
    "READY_FOR_MERGE", "BLOCKED", "CANCELLED",
)
FACTORY_PROJECT_ROLE_STAGE = {
    ("INTAKE", "SPECIFICATION"): "project_manager",
    ("SPECIFICATION", "INDEPENDENT_REVIEW"): "executor",
    ("INDEPENDENT_REVIEW", "TESTING"): "engineering_reviewer",
    ("TESTING", "CHIEF_APPROVAL"): "quality_assurance",
    ("CHIEF_APPROVAL", "READY_FOR_MERGE"): "chief",
}
FACTORY_PROJECT_OWNER_ROLE = {
    "INTAKE": "project_manager",
    "SPECIFICATION": "architect",
    "INDEPENDENT_REVIEW": "reviewer",
    "TESTING": "tester",
    "CHIEF_APPROVAL": "chief",
    "READY_FOR_MERGE": "chief",
    "BLOCKED": "project_manager",
    "CANCELLED": "chief",
}
ROLE_STAGE = {
    ("INTAKE", "SPECIFICATION"): "project_manager",
    ("SPECIFICATION", "ARCHITECTURE"): "architect",
    ("ARCHITECTURE", "IMPLEMENTATION"): "chief",
    ("IMPLEMENTATION", "INDEPENDENT_REVIEW"): "executor",
    ("INDEPENDENT_REVIEW", "TESTING"): "engineering_reviewer",
    ("TESTING", "CHIEF_APPROVAL"): "quality_assurance",
    ("CHIEF_APPROVAL", "READY_FOR_MERGE"): "chief",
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
    mode = db.execute("PRAGMA journal_mode").fetchone()
    if not mode or str(mode[0]).lower() != "wal":
        db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tasks (
      id TEXT PRIMARY KEY,
      request_id TEXT,
      title TEXT NOT NULL,
      goal TEXT NOT NULL,
      scope TEXT NOT NULL CHECK(scope IN ('IMI_ONLY','FACTORY_PROJECT')),
      project_id TEXT NOT NULL DEFAULT 'imi',
      repo_full_name TEXT,
      agent_job_id TEXT,
      agent_job_branch TEXT,
      created_by_user_id TEXT,
      created_by_channel TEXT,
      created_by_chat_id TEXT,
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


def create_task(
    db_path: str | Path, title: str, goal: str, actor: str = "IMI Gateway",
    request_id: str | None = None, *, scope: str = "IMI_ONLY",
    project_id: str = "imi", repo_full_name: str | None = None,
    created_by_user_id: str | None = None, created_by_channel: str | None = None,
    created_by_chat_id: str | None = None, evidence: dict[str, Any] | None = None,
    return_created: bool = False,
) -> str | tuple[str, bool]:
    if not isinstance(title, str) or not title.strip() or len(title) > 160:
        raise FactoryError("title and goal are required")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 2000:
        raise FactoryError("title and goal are required")
    if request_id is not None and (not re.fullmatch(r"[A-Za-z0-9._-]{8,80}", request_id)):
        raise FactoryError("invalid request_id")
    if scope not in {"IMI_ONLY", "FACTORY_PROJECT"}:
        raise FactoryError("scope is not allowlisted")
    if scope == "IMI_ONLY":
        if project_id != "imi" or repo_full_name not in (None, ""):
            raise FactoryError("IMI_ONLY tasks cannot select another project or repository")
        repo_full_name = None
    else:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", str(project_id)):
            raise FactoryError("invalid project_id")
        if repo_full_name is not None and (
            not isinstance(repo_full_name, str)
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}", repo_full_name)
        ):
            raise FactoryError("invalid repo_full_name")
    if evidence is not None and not isinstance(evidence, dict):
        raise FactoryError("evidence must be an object")
    task_id = uuid.uuid4().hex[:12]
    now = utc_now()
    evidence_json = json.dumps(evidence or {}, ensure_ascii=False, sort_keys=True)
    with connect(db_path) as db:
        inserted = db.execute(
            """INSERT OR IGNORE INTO tasks
               (id,request_id,title,goal,scope,project_id,repo_full_name,
                created_by_user_id,created_by_channel,created_by_chat_id,
                stage,owner_role,executor,implementation_sha,evidence_json,version,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (task_id, request_id, title.strip(), goal.strip(), scope, project_id, repo_full_name,
             created_by_user_id, created_by_channel, created_by_chat_id,
             "INTAKE", "project_manager", None, None, evidence_json, 1, now, now),
        )
        created = inserted.rowcount == 1
        if not created:
            existing = db.execute("SELECT * FROM tasks WHERE request_id=?", (request_id,)).fetchone()
            if existing is None:
                raise FactoryError("request_id conflict")
            same = (
                existing["title"] == title.strip()
                and existing["goal"] == goal.strip()
                and existing["scope"] == scope
                and existing["project_id"] == project_id
                and (existing["repo_full_name"] or None) == (repo_full_name or None)
            )
            if not same:
                raise FactoryError("request_id was already used for a different task")
            task_id = str(existing["id"])
        else:
            _audit(db, task_id, actor, "gateway_intake", "TASK_CREATED", {
                "scope": scope, "project_id": project_id, "repo_full_name": repo_full_name,
                "request_id": request_id,
            })
    return (task_id, created) if return_created else task_id


def _audit(db: sqlite3.Connection, task_id: str, actor: str, role: str, action: str, details: dict[str, Any]) -> None:
    db.execute(
        "INSERT INTO audit(task_id,actor,role,action,details_json,created_at) VALUES(?,?,?,?,?,?)",
        (task_id, actor, role, action, json.dumps(details, sort_keys=True), utc_now()),
    )


def _trusted_bridge_context(
    trusted_context: dict[str, Any] | None, role: str, row: sqlite3.Row | None = None,
) -> bool:
    if not isinstance(trusted_context, dict):
        return False
    if trusted_context.get("source") != "factory_bridge" or trusted_context.get("authorized") is not True:
        return False
    user_id = str(trusted_context.get("user_id") or "")
    channel = str(trusted_context.get("channel") or "")
    chat_id = str(trusted_context.get("chat_id") or "")
    if not user_id or channel != "telegram" or not chat_id:
        return False
    if role == "chief":
        return trusted_context.get("chief_authorized") is True
    if row is not None:
        owner = str(row["created_by_user_id"] or "")
        owner_channel = str(row["created_by_channel"] or "")
        owner_chat = str(row["created_by_chat_id"] or "")
        if owner and user_id != owner:
            return False
        if owner_channel and channel != owner_channel:
            return False
        if owner_chat and chat_id != owner_chat:
            return False
    return True


def ensure_worker_leases(db_path: str | Path) -> None:
    with connect(db_path) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS worker_leases (
          id TEXT PRIMARY KEY,
          task_id TEXT NOT NULL REFERENCES tasks(id),
          job_id TEXT NOT NULL UNIQUE,
          job_role TEXT NOT NULL CHECK(job_role IN ('implementation','audit')),
          branch TEXT NOT NULL,
          status TEXT NOT NULL CHECK(status IN ('ACTIVE','COMPLETED','FAILED','CANCELLED','EXPIRED')),
          lease_expires_at TEXT NOT NULL,
          heartbeat_at TEXT NOT NULL,
          attempt INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS worker_leases_active_role_unique
          ON worker_leases(task_id,job_role) WHERE status='ACTIVE';
        CREATE INDEX IF NOT EXISTS worker_leases_expiry_idx
          ON worker_leases(status,lease_expires_at);
        """)
        db.commit()


def attach_worker_lease(
    db_path: str | Path, task_id: str, *, job_id: str, job_role: str,
    branch: str, repo_full_name: str, expected_version: int | None = None,
    trusted_context: dict[str, Any] | None = None, lease_seconds: int = 86_400,
) -> tuple[dict[str, Any], bool]:
    if job_role not in {"implementation", "audit"}:
        raise FactoryError("invalid worker role")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", str(job_id)) or branch != f"agent-job/{job_id}":
        raise FactoryError("invalid worker job identity")
    ensure_worker_leases(db_path)
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat(timespec="seconds")
    expires = (now_dt + timedelta(seconds=max(1, min(int(lease_seconds), 172_800)))).isoformat(timespec="seconds")
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise FactoryError("task not found")
        if row["scope"] != "FACTORY_PROJECT" or not _trusted_bridge_context(trusted_context, "project_manager", row):
            raise FactoryError("worker attachment requires an authorized Factory Bridge identity")
        if expected_version is not None and row["version"] != expected_version:
            raise FactoryError("stale task version; reload before attaching worker")
        if row["repo_full_name"] != repo_full_name:
            raise FactoryError("worker repository does not match task")
        existing = db.execute("SELECT * FROM worker_leases WHERE job_id=?", (job_id,)).fetchone()
        if existing is not None:
            return dict(existing), True
        active = db.execute(
            "SELECT * FROM worker_leases WHERE task_id=? AND job_role=? AND status='ACTIVE'",
            (task_id, job_role),
        ).fetchone()
        if active is not None:
            raise FactoryError("an active worker lease already exists for this task role")
        if job_role == "implementation":
            if row["stage"] != "SPECIFICATION":
                raise FactoryError("implementation worker can only attach at SPECIFICATION")
            evidence = json.loads(row["evidence_json"] or "{}")
            task_updates = "agent_job_id=?,agent_job_branch=?,"
            params: list[Any] = [job_id, branch]
        else:
            if row["stage"] != "INDEPENDENT_REVIEW":
                raise FactoryError("audit worker can only attach at INDEPENDENT_REVIEW")
            evidence = json.loads(row["evidence_json"] or "{}")
            evidence["audit_job"] = {
                "agent_job_id": job_id, "branch": branch, "repo_full_name": repo_full_name,
                "status": "queued", "attached_at": now,
            }
            task_updates = "evidence_json=?,"
            params = [json.dumps(evidence, ensure_ascii=False, sort_keys=True)]
        attempt = int(db.execute(
            "SELECT COUNT(*) FROM worker_leases WHERE task_id=? AND job_role=?",
            (task_id, job_role),
        ).fetchone()[0]) + 1
        lease_id = uuid.uuid4().hex
        db.execute(
            """INSERT INTO worker_leases
               (id,task_id,job_id,job_role,branch,status,lease_expires_at,heartbeat_at,attempt,created_at,updated_at)
               VALUES(?,?,?,?,?,'ACTIVE',?,?,?,?,?)""",
            (lease_id, task_id, job_id, job_role, branch, expires, now, attempt, now, now),
        )
        params.extend([row["version"] + 1, now, task_id, row["version"]])
        cursor = db.execute(
            f"UPDATE tasks SET {task_updates}version=?,updated_at=? WHERE id=? AND version=?",
            tuple(params),
        )
        if cursor.rowcount != 1:
            raise FactoryError("concurrent task update detected")
        _audit(db, task_id, "Popebot", "gateway", "WORKER_LEASE_ATTACHED", {
            "job_id": job_id, "job_role": job_role, "branch": branch,
            "lease_expires_at": expires, "attempt": attempt,
        })
        lease = db.execute("SELECT * FROM worker_leases WHERE id=?", (lease_id,)).fetchone()
        return dict(lease), False


def renew_worker_lease(db_path: str | Path, job_id: str, lease_seconds: int = 86_400) -> bool:
    ensure_worker_leases(db_path)
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat(timespec="seconds")
    expires = (now_dt + timedelta(seconds=max(1, min(int(lease_seconds), 172_800)))).isoformat(timespec="seconds")
    with connect(db_path) as db:
        cursor = db.execute(
            "UPDATE worker_leases SET lease_expires_at=?,heartbeat_at=?,updated_at=? WHERE job_id=? AND status='ACTIVE'",
            (expires, now, now, job_id),
        )
        if cursor.rowcount:
            row = db.execute("SELECT task_id,job_role FROM worker_leases WHERE job_id=?", (job_id,)).fetchone()
            _audit(db, row["task_id"], "Popebot", "gateway", "WORKER_LEASE_RENEWED", {
                "job_id": job_id, "job_role": row["job_role"], "lease_expires_at": expires,
            })
        return cursor.rowcount == 1


def complete_worker_lease(db_path: str | Path, job_id: str, status: str = "COMPLETED") -> bool:
    if status not in {"COMPLETED", "FAILED", "CANCELLED", "EXPIRED"}:
        raise FactoryError("invalid worker lease terminal status")
    ensure_worker_leases(db_path)
    now = utc_now()
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM worker_leases WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return False
        if row["status"] != "ACTIVE":
            return row["status"] == status
        db.execute(
            "UPDATE worker_leases SET status=?,updated_at=? WHERE job_id=? AND status='ACTIVE'",
            (status, now, job_id),
        )
        _audit(db, row["task_id"], "Popebot", "gateway", "WORKER_LEASE_" + status, {
            "job_id": job_id, "job_role": row["job_role"],
        })
        return True


def list_worker_leases(db_path: str | Path, task_id: str) -> list[dict[str, Any]]:
    ensure_worker_leases(db_path)
    with connect(db_path) as db:
        return [dict(row) for row in db.execute(
            "SELECT * FROM worker_leases WHERE task_id=? ORDER BY created_at,attempt",
            (task_id,),
        ).fetchall()]


def recover_expired_worker_leases(db_path: str | Path, now: str | None = None) -> list[dict[str, str]]:
    ensure_worker_leases(db_path)
    now = now or utc_now()
    recovered: list[dict[str, str]] = []
    with connect(db_path) as db:
        rows = db.execute(
            "SELECT * FROM worker_leases WHERE status='ACTIVE' AND lease_expires_at<=? ORDER BY lease_expires_at",
            (now,),
        ).fetchall()
        for lease in rows:
            task = db.execute("SELECT * FROM tasks WHERE id=?", (lease["task_id"],)).fetchone()
            if task is None:
                db.execute(
                    "UPDATE worker_leases SET status='EXPIRED',updated_at=? WHERE job_id=?",
                    (now, lease["job_id"]),
                )
                continue
            try:
                evidence = json.loads(task["evidence_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                evidence = {}
            is_current = (
                lease["job_role"] == "implementation"
                and task["stage"] == "SPECIFICATION"
                and task["agent_job_id"] == lease["job_id"]
            )
            if lease["job_role"] == "audit":
                audit_job = evidence.get("audit_job")
                is_current = (
                    task["stage"] == "INDEPENDENT_REVIEW"
                    and isinstance(audit_job, dict)
                    and audit_job.get("agent_job_id") == lease["job_id"]
                )
                if is_current:
                    audit_job["status"] = "expired"
            db.execute(
                "UPDATE worker_leases SET status='EXPIRED',updated_at=? WHERE job_id=? AND status='ACTIVE'",
                (now, lease["job_id"]),
            )
            if is_current:
                evidence["last_error"] = "Worker lease expired; Chief retry is required."
                evidence["last_failed_job"] = {
                    "job_id": lease["job_id"], "job_role": lease["job_role"],
                    "lease_expires_at": lease["lease_expires_at"],
                }
                db.execute(
                    """UPDATE tasks SET stage='BLOCKED',owner_role='project_manager',
                       evidence_json=?,version=version+1,updated_at=? WHERE id=? AND version=?""",
                    (json.dumps(evidence, ensure_ascii=False, sort_keys=True), now, task["id"], task["version"]),
                )
                recovered.append({"task_id": task["id"], "job_id": lease["job_id"], "job_role": lease["job_role"]})
            _audit(db, lease["task_id"], "Factory Lease Recovery", "system", "WORKER_LEASE_EXPIRED", {
                "job_id": lease["job_id"], "job_role": lease["job_role"], "recovered_task": is_current,
            })
    return recovered


def transition_task(
    db_path: str | Path,
    task_id: str,
    target: str,
    role: str,
    actor: str,
    evidence: dict[str, Any],
    expected_version: int | None = None,
    *,
    trusted_context: dict[str, Any] | None = None,
    extra_updates: dict[str, Any] | None = None,
) -> int:
    if target not in STAGES or not isinstance(evidence, dict):
        raise FactoryError("invalid target stage or evidence")
    if role not in ROLE_NAMES:
        raise FactoryError("unknown role")
    if actor != ROLE_NAMES[role]:
        raise FactoryError("actor identity does not match the authorized role")
    ensure_worker_leases(db_path)
    with connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise FactoryError("task not found")
        if expected_version is not None and row["version"] != expected_version:
            raise FactoryError("stale task version; reload before retry")
        current = row["stage"]
        is_factory_project = row["scope"] == "FACTORY_PROJECT"
        bridge_ok = is_factory_project and _trusted_bridge_context(trusted_context, role, row)
        if target == "BLOCKED":
            if role not in {"project_manager", "architect", "engineering_reviewer", "quality_assurance", "chief"}:
                raise FactoryError("role cannot block tasks")
            if role == "chief":
                if not (_chief_context() or bridge_ok):
                    raise FactoryError("Chief identity is not authenticated")
            elif not (_role_context(role) or bridge_ok):
                raise FactoryError("role identity is not authenticated")
            if not evidence.get("reason") and not evidence.get("last_error"):
                raise FactoryError("blocking a task requires a reason")
        elif target == "CANCELLED":
            if role != "chief" or not (_chief_context() or bridge_ok):
                raise FactoryError("cancelling a task requires authenticated Chief identity")
            if current in {"CANCELLED", "READY_FOR_MERGE"}:
                raise FactoryError("task is already terminal")
            if not evidence.get("reason"):
                raise FactoryError("cancellation requires a reason")
        elif current == "BLOCKED":
            if target not in {"INTAKE", "SPECIFICATION", "ARCHITECTURE", "IMPLEMENTATION", "INDEPENDENT_REVIEW", "TESTING", "CHIEF_APPROVAL"}:
                raise FactoryError("invalid unblock target")
            if role != "chief" or not (_chief_context() or bridge_ok):
                raise FactoryError("unblocking requires authenticated Chief identity")
            if not evidence.get("reason"):
                raise FactoryError("unblocking requires a reason")
        else:
            transitions = FACTORY_PROJECT_ROLE_STAGE if is_factory_project else ROLE_STAGE
            required = transitions.get((current, target))
            if required is None or required != role:
                raise FactoryError(f"forbidden transition: {current} -> {target} for {role}")
            if role == "chief":
                if not (_chief_context() or bridge_ok):
                    raise FactoryError("Chief identity is not authenticated")
            elif not (_role_context(role) or bridge_ok):
                raise FactoryError("role identity is not authenticated")
        if target == "IMPLEMENTATION":
            architecture_sha = evidence.get("architecture_sha")
            if not isinstance(architecture_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", architecture_sha):
                raise FactoryError("Chief implementation approval requires a full 40-character architecture SHA")
            if not evidence.get("approval_ref"):
                raise FactoryError("Chief implementation approval requires an approval_ref")
        if target == "INDEPENDENT_REVIEW":
            impl_sha = evidence.get("implementation_sha")
            if not isinstance(impl_sha, str) or not re.fullmatch(r"[0-9a-fA-F]{40,64}", impl_sha):
                raise FactoryError("a full implementation SHA is required")
            db.execute("UPDATE tasks SET implementation_sha=? WHERE id=?", (impl_sha.lower(), task_id))
        if target == "TESTING":
            if evidence.get("reviewed_sha") != row["implementation_sha"]:
                raise FactoryError("review must bind to the exact implementation SHA")
            if not evidence.get("reviewer") or evidence.get("reviewer") == row["executor"]:
                raise FactoryError("independent reviewer must differ from executor")
            if evidence.get("review_status") not in {"PASS", "PASS_WITH_NOTES"}:
                raise FactoryError("independent engineering review did not pass")
        if target == "CHIEF_APPROVAL":
            if evidence.get("tested_sha") != row["implementation_sha"] or evidence.get("qa_status") != "PASS":
                raise FactoryError("QA must pass on the exact implementation SHA")
            if evidence.get("reviewed_sha") != row["implementation_sha"] or evidence.get("review_status") not in {"PASS", "PASS_WITH_NOTES"}:
                raise FactoryError("independent review must pass on the exact implementation SHA")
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
                raise FactoryError("valid independent review evidence is required")
            if not evidence.get("test_run_url"):
                raise FactoryError("QA run evidence URL is required")
        if target == "READY_FOR_MERGE":
            duplicate = db.execute(
                "SELECT 1 FROM approvals WHERE task_id=? AND approval_ref=?",
                (task_id, str(evidence["approval_ref"])),
            ).fetchone()
            if not duplicate:
                db.execute(
                    "INSERT INTO approvals(task_id,approver,decision,evidence_sha,approval_ref,created_at) VALUES(?,?,?,?,?,?)",
                    (task_id, actor, "APPROVE", row["implementation_sha"] or "", str(evidence["approval_ref"]), utc_now()),
                )
        next_version = row["version"] + 1
        executor = actor if role == "executor" and target == "INDEPENDENT_REVIEW" else row["executor"]
        owner_role = FACTORY_PROJECT_OWNER_ROLE.get(target, row["owner_role"]) if is_factory_project else row["owner_role"]
        updates: dict[str, Any] = {
            "stage": target, "executor": executor, "owner_role": owner_role,
            "evidence_json": json.dumps(evidence, ensure_ascii=False, sort_keys=True),
            "version": next_version, "updated_at": utc_now(),
        }
        if target == "INDEPENDENT_REVIEW":
            updates["implementation_sha"] = str(evidence["implementation_sha"]).lower()
        allowed_extra = {"agent_job_id", "agent_job_branch", "owner_role"}
        for key, value in (extra_updates or {}).items():
            if key not in allowed_extra:
                raise FactoryError(f"task field is not allowlisted for transition: {key}")
            updates[key] = value
        set_clause = ",".join(f"{key}=?" for key in updates)
        cursor = db.execute(
            f"UPDATE tasks SET {set_clause} WHERE id=? AND version=?",
            (*updates.values(), task_id, row["version"]),
        )
        if cursor.rowcount != 1:
            raise FactoryError("concurrent task update detected")
        if target in {"BLOCKED", "CANCELLED"}:
            terminal = "FAILED" if target == "BLOCKED" else "CANCELLED"
            db.execute(
                "UPDATE worker_leases SET status=?,updated_at=? WHERE task_id=? AND status='ACTIVE'",
                (terminal, utc_now(), task_id),
            )
        elif target == "INDEPENDENT_REVIEW":
            db.execute(
                "UPDATE worker_leases SET status='COMPLETED',updated_at=? WHERE task_id=? AND job_role='implementation' AND status='ACTIVE'",
                (utc_now(), task_id),
            )
        elif target == "CHIEF_APPROVAL":
            db.execute(
                "UPDATE worker_leases SET status='COMPLETED',updated_at=? WHERE task_id=? AND job_role='audit' AND status='ACTIVE'",
                (utc_now(), task_id),
            )
        _audit(db, task_id, actor, role, "STAGE_CHANGED", {"from": current, "to": target, "evidence": evidence})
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
    ensure_worker_leases(db_path)
