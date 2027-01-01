from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

V2_PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "v2" / "current"
if str(V2_PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(V2_PACKAGE_ROOT))

from software_factory_v2.engine import (
    FactoryError as EngineFactoryError,
    attach_worker_lease as engine_attach_worker_lease,
    complete_worker_lease as engine_complete_worker_lease,
    list_worker_leases as engine_list_worker_leases,
    recover_expired_worker_leases as engine_recover_expired_worker_leases,
    transition_task as engine_transition_task,
)
from software_factory_v2.task_manifest import dispatch_manifest_data

BASE = Path("/home/imi-runner/imi-runtime/software-factory/bridge")
PROJECTS = Path("/opt/imi/factory/projects")
BUILD_LOGS = Path("/opt/imi/factory/logs")
PROJECT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
REQUEST_RE = re.compile(r"^[A-Za-z0-9._-]{8,80}$")
STAGES = {
    "INTAKE", "SPECIFICATION", "ARCHITECTURE", "IMPLEMENTATION",
    "INDEPENDENT_REVIEW", "TESTING", "CHIEF_APPROVAL",
    "READY_FOR_MERGE", "BLOCKED", "CANCELLED",
}
RETRY_TARGETS = {
    "INTAKE", "SPECIFICATION", "ARCHITECTURE",
    "IMPLEMENTATION", "INDEPENDENT_REVIEW", "TESTING",
}


class FactoryAPIError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_connect(db_path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(db_path), timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=15000")
    # Changing journal mode requires an exclusive lock. Check first so concurrent
    # request connections do not repeatedly attempt the WAL transition.
    mode = db.execute("PRAGMA journal_mode").fetchone()
    if not mode or str(mode[0]).lower() != "wal":
        db.execute("PRAGMA journal_mode=WAL")
    return db


@contextmanager
def db_session(db_path: str | Path):
    db = db_connect(db_path)
    try:
        with db:
            yield db
    finally:
        db.close()


def _ensure_worker_leases_schema(db: sqlite3.Connection) -> None:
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


def migrate_multi_project_schema(db_path: str | Path) -> dict[str, Any]:
    """Add project_id and a generic project scope without losing existing IMI rows."""
    db = sqlite3.connect(str(db_path), timeout=30)
    db.execute("PRAGMA foreign_keys=OFF")
    try:
        cols = {r[1] for r in db.execute("PRAGMA table_info(tasks)")}
        row = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='tasks'"
        ).fetchone()
        if not row:
            raise FactoryAPIError("schema_missing", "Factory tasks table is missing", 500)
        table_sql = row[0] or ""
        required_cols = {
            "project_id", "repo_full_name", "agent_job_id", "agent_job_branch",
            "created_by_user_id", "created_by_channel", "created_by_chat_id",
        }
        if required_cols.issubset(cols) and "FACTORY_PROJECT" in table_sql:
            db.execute("PRAGMA foreign_keys=ON")
            _ensure_worker_leases_schema(db)
            db.execute("PRAGMA user_version=1")
            db.commit()
            violations = db.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise FactoryAPIError("foreign_key_violation", "Factory database foreign-key check failed", 500)
            return {"migrated": False, "reason": "already_current", "schema_version": 1}

        old_indexes = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='tasks' AND sql IS NOT NULL"
        ).fetchall()
        old_triggers = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='tasks' AND sql IS NOT NULL"
        ).fetchall()
        project_expr = "project_id" if "project_id" in cols else "'imi'"
        repo_expr = "repo_full_name" if "repo_full_name" in cols else "NULL"
        job_expr = "agent_job_id" if "agent_job_id" in cols else "NULL"
        branch_expr = "agent_job_branch" if "agent_job_branch" in cols else "NULL"
        user_expr = "created_by_user_id" if "created_by_user_id" in cols else "NULL"
        channel_expr = "created_by_channel" if "created_by_channel" in cols else "NULL"
        chat_expr = "created_by_chat_id" if "created_by_chat_id" in cols else "NULL"

        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE tasks_new (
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
            )
        """)
        db.execute(f"""
            INSERT INTO tasks_new
              (id,request_id,title,goal,scope,project_id,repo_full_name,agent_job_id,
               agent_job_branch,created_by_user_id,created_by_channel,created_by_chat_id,
               stage,owner_role,executor,implementation_sha,evidence_json,version,created_at,updated_at)
            SELECT id,request_id,title,goal,scope,{project_expr},{repo_expr},{job_expr},
                   {branch_expr},{user_expr},{channel_expr},{chat_expr},
                   stage,owner_role,executor,implementation_sha,evidence_json,version,created_at,updated_at
            FROM tasks
        """)
        db.execute("DROP TABLE tasks")
        db.execute("ALTER TABLE tasks_new RENAME TO tasks")
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS tasks_request_id_unique "
            "ON tasks(request_id) WHERE request_id IS NOT NULL"
        )
        for (sql,) in old_indexes:
            if "tasks_request_id_unique" not in sql:
                db.execute(sql)
        for (sql,) in old_triggers:
            db.execute(sql)
        db.commit()
        db.execute("PRAGMA foreign_keys=ON")
        _ensure_worker_leases_schema(db)
        db.execute("PRAGMA user_version=1")
        db.commit()
        violations = db.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise FactoryAPIError("foreign_key_violation", "Factory database foreign-key check failed", 500)
        return {
            "migrated": True, "project_id_default": "imi",
            "scope_values": ["IMI_ONLY", "FACTORY_PROJECT"],
            "added_columns": sorted(required_cols),
            "schema_version": 1,
        }
    except Exception:
        if db.in_transaction:
            db.rollback()
        db.execute("PRAGMA foreign_keys=ON")
        raise
    finally:
        db.close()


def _task_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    try:
        item["evidence"] = json.loads(item.pop("evidence_json", "{}") or "{}")
    except (TypeError, json.JSONDecodeError):
        item["evidence"] = {}
    return item


def create_factory_task(
    db_path: str | Path, *, request_id: str, project_id: str,
    title: str, goal: str, repo_full_name: str | None = None,
    user_id: str = "", channel: str = "", chat_id: str = "",
    actor: str = "Popebot Telegram",
) -> tuple[dict[str, Any], bool]:
    if not isinstance(request_id, str) or not REQUEST_RE.fullmatch(request_id):
        raise FactoryAPIError("invalid_request_id", "request_id is invalid")
    if not isinstance(project_id, str) or not PROJECT_RE.fullmatch(project_id):
        raise FactoryAPIError("invalid_project_id", "project_id is invalid")
    if not isinstance(title, str) or not title.strip() or len(title) > 160:
        raise FactoryAPIError("invalid_title", "title is invalid")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 2000:
        raise FactoryAPIError("invalid_goal", "goal is invalid")
    project_id = project_id.lower()
    if project_id == "imi":
        scope = "IMI_ONLY"
        repo_full_name = None
    else:
        scope = "FACTORY_PROJECT"
        if repo_full_name is not None and (
            not isinstance(repo_full_name, str) or not re.fullmatch(
                r"[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}", repo_full_name
            )
        ):
            raise FactoryAPIError("invalid_repo", "repo_full_name is invalid")
    manifest = {
        "operation": "create_task",
        "request_id": request_id,
        "title": title.strip(),
        "goal": goal.strip(),
        "scope": scope,
    }
    if scope == "FACTORY_PROJECT":
        manifest["project_id"] = project_id
        manifest["repo_full_name"] = repo_full_name
    try:
        result = dispatch_manifest_data(
            db_path, manifest, actor=actor,
            user_id=user_id or None, channel=channel or None, chat_id=chat_id or None,
        )
    except (ValueError, RuntimeError) as exc:
        code = "request_id_conflict" if "request_id" in str(exc).lower() else "invalid_manifest"
        raise FactoryAPIError(code, str(exc), 409 if code == "request_id_conflict" else 400) from exc
    task = result.get("task")
    if not isinstance(task, dict):
        raise FactoryAPIError("manifest_task_missing", "Factory V2 manifest did not return a task", 500)
    return task, bool(result.get("created"))

def list_tasks(
    db_path: str | Path, project_id: str | None = None, limit: int = 50, *,
    user_id: str | None = None, channel: str = "", chat_id: str = "",
) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    with db_connect(db_path) as db:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id:
            clauses.append("project_id=?")
            params.append(project_id)
        if user_id is not None and not is_chief(user_id, channel, chat_id):
            clauses.extend(["created_by_user_id=?", "created_by_channel=?", "created_by_chat_id=?"])
            params.extend([user_id, channel, chat_id])
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = db.execute(
            "SELECT * FROM tasks" + where + " ORDER BY created_at DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
        return [_task_dict(row) or {} for row in rows]


def get_task(
    db_path: str | Path, task_id: str, *,
    user_id: str | None = None, channel: str = "", chat_id: str = "",
) -> dict[str, Any]:
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None or (
            user_id is not None and not _creator_or_chief(row, user_id, channel, chat_id)
        ):
            raise FactoryAPIError("task_not_found", "task not found", 404)
        return _task_dict(row) or {}


def _creator_or_chief(row: sqlite3.Row, user_id: str, channel: str, chat_id: str) -> bool:
    if is_chief(user_id, channel, chat_id):
        return True
    expected = (
        str(row["created_by_user_id"] or ""),
        str(row["created_by_channel"] or ""),
        str(row["created_by_chat_id"] or ""),
    )
    actual = (str(user_id), str(channel), str(chat_id))
    return bool(expected[0] and expected[1] and expected[2]) and all(
        hmac.compare_digest(a, b) for a, b in zip(expected, actual)
    )


def _factory_bridge_context(
    row: sqlite3.Row, user_id: str, channel: str, chat_id: str, *, job_id: str = "",
) -> dict[str, Any]:
    if row["scope"] != "FACTORY_PROJECT":
        raise FactoryAPIError("factory_project_scope_required", "Telegram Factory operations cannot mutate IMI_ONLY tasks", 403)
    return {
        "source": "factory_bridge",
        "authorized": True,
        "chief_authorized": bool(user_id and is_chief(user_id, channel, chat_id)),
        "user_id": user_id,
        "channel": channel,
        "chat_id": chat_id,
        "job_id": job_id,
    }


def _engine_transition(
    db_path: str | Path, task_id: str, target: str, role: str, actor: str,
    evidence: dict[str, Any], expected_version: int, trusted_context: dict[str, Any],
    extra_updates: dict[str, Any] | None = None,
) -> int:
    try:
        return engine_transition_task(
            db_path, task_id, target, role, actor, evidence,
            expected_version=expected_version, trusted_context=trusted_context,
            extra_updates=extra_updates,
        )
    except EngineFactoryError as exc:
        message = str(exc)
        code = "stale_task_version" if "stale task version" in message or "concurrent task update" in message else "invalid_transition"
        raise FactoryAPIError(code, message, 409) from exc


def _append_bridge_audit(
    db_path: str | Path, task_id: str, actor: str, role: str,
    action: str, details: dict[str, Any],
) -> None:
    """Append a compatibility event after the canonical V2 transition."""
    with db_session(db_path) as db:
        db.execute(
            "INSERT INTO audit(task_id,actor,role,action,details_json,created_at) VALUES(?,?,?,?,?,?)",
            (task_id, actor, role, action, json.dumps(details, ensure_ascii=False, sort_keys=True), utc_now()),
        )


def attach_agent_job(
    db_path: str | Path, task_id: str, *, agent_job_id: str, branch: str,
    user_id: str, channel: str, chat_id: str,
) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", str(agent_job_id)):
        raise FactoryAPIError("invalid_agent_job_id", "agent_job_id is invalid")
    if branch != f"agent-job/{agent_job_id}":
        raise FactoryAPIError("invalid_agent_job_branch", "agent job branch does not match its id")
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if not _creator_or_chief(row, user_id, channel, chat_id):
        raise FactoryAPIError("task_owner_required", "only the task creator or Chief can attach an agent job", 403)
    context = _factory_bridge_context(row, user_id, channel, chat_id, job_id=agent_job_id)
    if row["stage"] in {"CANCELLED", "READY_FOR_MERGE"}:
        raise FactoryAPIError("task_not_runnable", "task is not eligible for an agent job", 409)
    if row["stage"] == "INTAKE":
        evidence = json.loads(row["evidence_json"] or "{}")
        _engine_transition(
            db_path, task_id, "SPECIFICATION", "project_manager",
            "Bounded Factory Orchestrator", evidence, row["version"], context,
        )
        with db_connect(db_path) as db:
            row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    elif row["stage"] != "SPECIFICATION":
        raise FactoryAPIError("task_not_runnable", "implementation worker can only attach at INTAKE or SPECIFICATION", 409)
    try:
        engine_attach_worker_lease(
            db_path, task_id, job_id=agent_job_id, job_role="implementation",
            branch=branch, repo_full_name=str(row["repo_full_name"] or ""),
            expected_version=row["version"], trusted_context=context,
        )
    except EngineFactoryError as exc:
        raise FactoryAPIError("worker_lease_attach_failed", str(exc), 409) from exc
    _append_bridge_audit(
        db_path, task_id, "Popebot Telegram", "gateway", "AGENT_JOB_ATTACHED",
        {"agent_job_id": agent_job_id, "branch": branch, "job_role": "implementation"},
    )
    return get_task(db_path, task_id)

def attach_worker_job(
    db_path: str | Path, task_id: str, *, job_role: str, agent_job_id: str,
    branch: str, repo_full_name: str, user_id: str, channel: str, chat_id: str,
) -> tuple[dict[str, Any], bool]:
    if job_role != "audit":
        raise FactoryAPIError("invalid_worker_role", "only the audit worker is supported")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", str(agent_job_id)):
        raise FactoryAPIError("invalid_agent_job_id", "agent_job_id is invalid")
    if branch != f"agent-job/{agent_job_id}":
        raise FactoryAPIError("invalid_agent_job_branch", "agent job branch does not match its id")
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if not _creator_or_chief(row, user_id, channel, chat_id):
        raise FactoryAPIError("task_owner_required", "only the task creator or Chief can attach a worker", 403)
    if row["stage"] != "INDEPENDENT_REVIEW":
        raise FactoryAPIError("task_not_ready_for_audit", "task is not waiting for independent audit", 409)
    if repo_full_name != row["repo_full_name"]:
        raise FactoryAPIError("worker_repo_mismatch", "worker repository does not match the task", 409)
    try:
        evidence = json.loads(row["evidence_json"] or "{}")
    except (TypeError, json.JSONDecodeError):
        evidence = {}
    current = evidence.get("audit_job")
    if isinstance(current, dict):
        if current.get("agent_job_id") == agent_job_id and current.get("branch") == branch:
            return get_task(db_path, task_id), True
        raise FactoryAPIError("audit_worker_already_attached", "an audit worker is already attached", 409)
    context = _factory_bridge_context(row, user_id, channel, chat_id, job_id=agent_job_id)
    try:
        _, duplicate = engine_attach_worker_lease(
            db_path, task_id, job_id=agent_job_id, job_role="audit",
            branch=branch, repo_full_name=repo_full_name,
            expected_version=row["version"], trusted_context=context,
        )
    except EngineFactoryError as exc:
        raise FactoryAPIError("worker_lease_attach_failed", str(exc), 409) from exc
    return get_task(db_path, task_id), duplicate

def record_agent_completion(
    db_path: str | Path, task_id: str, *, agent_job_id: str, branch: str,
    repo_full_name: str, exit_code: int | None, job_role: str = "implementation",
    base_branch: str = "", design_evidence: bool = False,
    head_sha: str = "", has_implementation_changes: bool = False, pr_url: str = "",
    summary: str = "", error_message: str = "", report: dict[str, Any] | None = None,
    test_run_url: str = "",
) -> tuple[dict[str, Any], bool]:
    """Validate worker evidence and delegate all Factory task transitions to V2."""
    if job_role not in {"implementation", "audit"}:
        raise FactoryAPIError("invalid_job_role", "job_role is invalid")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", str(agent_job_id)):
        raise FactoryAPIError("invalid_agent_job_id", "agent_job_id is invalid")
    if branch != f"agent-job/{agent_job_id}":
        raise FactoryAPIError("invalid_agent_job_branch", "agent job branch does not match its id")
    if not isinstance(repo_full_name, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}", repo_full_name
    ):
        raise FactoryAPIError("invalid_repo", "repo_full_name is invalid")
    if exit_code is not None and (
        isinstance(exit_code, bool) or not isinstance(exit_code, int) or exit_code < 0 or exit_code > 255
    ):
        raise FactoryAPIError("invalid_exit_code", "exit_code is invalid")
    if not isinstance(summary, str) or len(summary) > 2000:
        raise FactoryAPIError("invalid_summary", "summary is invalid")
    if not isinstance(error_message, str) or len(error_message) > 2000:
        raise FactoryAPIError("invalid_error_message", "error_message is invalid")
    if report is not None and (not isinstance(report, dict) or len(json.dumps(report, ensure_ascii=False)) > 10000):
        raise FactoryAPIError("invalid_report", "worker report is invalid or too large")

    sha_valid = bool(re.fullmatch(r"[0-9a-fA-F]{40,64}", str(head_sha or "")))
    pr_valid = bool(re.fullmatch(
        rf"https://github\.com/{re.escape(repo_full_name)}/pull/[1-9][0-9]*",
        str(pr_url or ""),
    ))
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if row["scope"] != "FACTORY_PROJECT":
        raise FactoryAPIError("factory_project_scope_required", "Telegram worker callbacks cannot mutate IMI_ONLY tasks", 403)
    if row["repo_full_name"] != repo_full_name:
        raise FactoryAPIError("worker_repo_mismatch", "worker repository does not match the task", 409)
    try:
        evidence = json.loads(row["evidence_json"] or "{}")
    except (TypeError, json.JSONDecodeError):
        evidence = {}
    history = evidence.get("agent_jobs")
    if not isinstance(history, list):
        history = []
    if any(
        isinstance(item, dict) and item.get("agent_job_id") == agent_job_id
        and item.get("job_role") == job_role for item in history
    ):
        return get_task(db_path, task_id), True

    now = utc_now()
    if job_role == "implementation":
        if (
            row["agent_job_id"] != agent_job_id
            or row["agent_job_branch"] != branch
            or row["repo_full_name"] != repo_full_name
        ):
            raise FactoryAPIError("agent_job_mismatch", "completion does not match the active task job", 409)
        success = exit_code == 0 and bool(has_implementation_changes) and bool(design_evidence) and sha_valid and pr_valid
        record = {
            "agent_job_id": agent_job_id, "job_role": job_role, "branch": branch,
            "repo_full_name": repo_full_name, "base_branch": base_branch,
            "design_evidence": bool(design_evidence), "exit_code": exit_code,
            "head_sha": head_sha if sha_valid else "",
            "has_implementation_changes": bool(has_implementation_changes),
            "pr_url": pr_url if pr_valid else "", "summary": summary.strip(),
            "error_message": error_message.strip(), "completed_at": now,
        }
        history.append(record)
        evidence["agent_jobs"] = history[-30:]
        if row["stage"] in {"CANCELLED", "READY_FOR_MERGE"}:
            evidence["late_completion"] = record
            with db_session(db_path) as db:
                db.execute(
                    "UPDATE tasks SET evidence_json=?,version=version+1,updated_at=? WHERE id=? AND version=?",
                    (json.dumps(evidence, ensure_ascii=False, sort_keys=True), now, task_id, row["version"]),
                )
                db.execute(
                    "INSERT INTO audit(task_id,actor,role,action,details_json,created_at) VALUES(?,?,?,?,?,?)",
                    (task_id, "Popebot Agent Runtime", "worker", "AGENT_JOB_COMPLETED_AFTER_TERMINAL_STATE",
                     json.dumps({"job_role": job_role, "agent_job_id": agent_job_id}, sort_keys=True), now),
                )
            return get_task(db_path, task_id), False
        if success:
            evidence["implementation"] = record
            evidence["implementation_sha"] = head_sha.lower()
            evidence["implementation_pr_url"] = pr_url
            target, role, actor = "INDEPENDENT_REVIEW", "executor", "Bounded Factory Executor"
        else:
            failure = error_message.strip() or (
                "Agent job exited unsuccessfully." if exit_code != 0
                else "Implementation changes, required design documents, commit SHA, or pull request evidence is missing."
            )
            evidence["last_error"] = failure[:2000]
            evidence["last_failed_job"] = record
            target, role, actor = "BLOCKED", "project_manager", "Bounded Factory Orchestrator"
        context = _factory_bridge_context(
            row, str(row["created_by_user_id"] or ""), str(row["created_by_channel"] or ""),
            str(row["created_by_chat_id"] or ""), job_id=agent_job_id,
        )
        _engine_transition(db_path, task_id, target, role, actor, evidence, row["version"], context)
        engine_complete_worker_lease(db_path, agent_job_id, "COMPLETED" if success else "FAILED")
        if success:
            _append_bridge_audit(
                db_path, task_id, "Popebot Agent Runtime", "worker", "AGENT_IMPLEMENTATION_COMPLETED",
                {"agent_job_id": agent_job_id, "head_sha": head_sha.lower(), "pr_url": pr_url},
            )
        return get_task(db_path, task_id), False

    audit_job = evidence.get("audit_job")
    if (
        not isinstance(audit_job, dict)
        or audit_job.get("agent_job_id") != agent_job_id
        or audit_job.get("branch") != branch
        or audit_job.get("repo_full_name") != repo_full_name
    ):
        raise FactoryAPIError("audit_job_mismatch", "completion does not match the attached audit worker", 409)
    impl_sha = str(row["implementation_sha"] or "")
    report = report if isinstance(report, dict) else {}
    review_status = report.get("review_status")
    qa_status = report.get("qa_status")
    reviewed_sha = str(report.get("reviewed_sha") or "")
    tested_sha = str(report.get("tested_sha") or "")
    findings = report.get("findings")
    commands = report.get("commands")
    results = report.get("results")
    blockers = report.get("blockers")
    expected_url = bool(re.fullmatch(
        rf"https://github\.com/{re.escape(repo_full_name)}/blob/{re.escape(branch)}/logs/{re.escape(agent_job_id)}/audit-report\.json",
        str(test_run_url or ""),
    ))
    success = (
        row["stage"] == "INDEPENDENT_REVIEW"
        and exit_code == 0 and sha_valid and not has_implementation_changes
        and bool(impl_sha) and reviewed_sha == impl_sha and tested_sha == impl_sha
        and report.get("design_status") == "PASS"
        and review_status in {"PASS", "PASS_WITH_NOTES"} and qa_status == "PASS"
        and isinstance(findings, list) and len(findings) <= 30
        and isinstance(commands, list) and 1 <= len(commands) <= 30
        and isinstance(results, list) and 1 <= len(results) <= 30
        and isinstance(blockers, list) and len(blockers) == 0
        and expected_url
    )
    record = {
        "agent_job_id": agent_job_id, "job_role": job_role, "branch": branch,
        "repo_full_name": repo_full_name, "exit_code": exit_code,
        "head_sha": head_sha if sha_valid else "",
        "has_implementation_changes": bool(has_implementation_changes),
        "report": report, "test_run_url": test_run_url if expected_url else "",
        "error_message": error_message.strip(), "completed_at": now,
    }
    history.append(record)
    evidence["agent_jobs"] = history[-30:]
    audit_job["status"] = "completed" if success else "failed"
    audit_job["completed_at"] = now
    audit_job["head_sha"] = head_sha if sha_valid else ""
    if success:
        evidence["design_status"] = "PASS"
        evidence["review_status"] = review_status
        evidence["reviewer"] = agent_job_id
        evidence["reviewed_sha"] = impl_sha
        evidence["qa_status"] = qa_status
        evidence["tested_sha"] = impl_sha
        evidence["test_run_url"] = test_run_url
        evidence["audit_report"] = report
        evidence["audit_report_sha"] = head_sha.lower()
        context = _factory_bridge_context(
            row, str(row["created_by_user_id"] or ""), str(row["created_by_channel"] or ""),
            str(row["created_by_chat_id"] or ""), job_id=agent_job_id,
        )
        version = _engine_transition(
            db_path, task_id, "TESTING", "engineering_reviewer",
            "Independent Engineering Reviewer", evidence, row["version"], context,
        )
        try:
            _engine_transition(
                db_path, task_id, "CHIEF_APPROVAL", "quality_assurance",
                "Independent QA", evidence, version, context,
            )
        except FactoryAPIError as exc:
            evidence["last_error"] = str(exc)[:2000]
            _engine_transition(
                db_path, task_id, "BLOCKED", "project_manager",
                "Bounded Factory Orchestrator", evidence, version, context,
            )
            engine_complete_worker_lease(db_path, agent_job_id, "FAILED")
            return get_task(db_path, task_id), False
        engine_complete_worker_lease(db_path, agent_job_id, "COMPLETED")
        return get_task(db_path, task_id), False

    failure = error_message.strip() or "Independent review or QA evidence did not pass validation."
    evidence["last_error"] = failure[:2000]
    evidence["last_failed_job"] = record
    context = _factory_bridge_context(
        row, str(row["created_by_user_id"] or ""), str(row["created_by_channel"] or ""),
        str(row["created_by_chat_id"] or ""), job_id=agent_job_id,
    )
    _engine_transition(
        db_path, task_id, "BLOCKED", "project_manager",
        "Bounded Factory Orchestrator", evidence, row["version"], context,
    )
    engine_complete_worker_lease(db_path, agent_job_id, "FAILED")
    return get_task(db_path, task_id), False

def block_task(
    db_path: str | Path, task_id: str, *, user_id: str, channel: str,
    chat_id: str, reason: str,
) -> dict[str, Any]:
    if not reason.strip() or len(reason) > 1000:
        raise FactoryAPIError("reason_required", "a block reason is required")
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if not _creator_or_chief(row, user_id, channel, chat_id):
        raise FactoryAPIError("task_owner_required", "only the task creator or Chief can block this task", 403)
    if row["stage"] in {"CANCELLED", "READY_FOR_MERGE", "BLOCKED"}:
        if row["stage"] == "BLOCKED":
            return get_task(db_path, task_id)
        raise FactoryAPIError("task_not_blockable", "task cannot be blocked from its current stage", 409)
    context = _factory_bridge_context(row, user_id, channel, chat_id)
    evidence = json.loads(row["evidence_json"] or "{}")
    evidence["last_error"] = reason.strip()
    evidence["block_reason"] = reason.strip()
    _engine_transition(
        db_path, task_id, "BLOCKED", "project_manager",
        "Bounded Factory Orchestrator", evidence, row["version"], context,
    )
    return get_task(db_path, task_id)

def list_task_events(
    db_path: str | Path, task_id: str, limit: int = 100, *,
    user_id: str | None = None, channel: str = "", chat_id: str = "",
) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 200))
    with db_connect(db_path) as db:
        task = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if task is None or (
            user_id is not None and not _creator_or_chief(task, user_id, channel, chat_id)
        ):
            raise FactoryAPIError("task_not_found", "task not found", 404)
        rows = db.execute(
            "SELECT id,task_id,actor,role,action,details_json,created_at "
            "FROM audit WHERE task_id=? ORDER BY id DESC LIMIT ?",
            (task_id, limit),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["details"] = json.loads(item.pop("details_json") or "{}")
            except json.JSONDecodeError:
                item["details"] = {}
            result.append(item)
        return result


def list_projects(
    db_path: str | Path, *, user_id: str | None = None,
    channel: str = "", chat_id: str = "",
) -> list[dict[str, str]]:
    projects: dict[str, dict[str, str]] = {}
    chief_view = user_id is None or is_chief(user_id, channel, chat_id)
    if chief_view and PROJECTS.is_dir():
        for path in sorted(PROJECTS.iterdir(), key=lambda p: p.name.lower()):
            if path.is_dir() and PROJECT_RE.fullmatch(path.name):
                projects[path.name.lower()] = {
                    "project_id": path.name.lower(),
                    "name": path.name,
                    "repo_full_name": "",
                }
    with db_session(db_path) as db:
        if chief_view:
            rows = db.execute(
                "SELECT project_id,MAX(repo_full_name) AS repo_full_name "
                "FROM tasks GROUP BY project_id ORDER BY project_id"
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT project_id,MAX(repo_full_name) AS repo_full_name "
                "FROM tasks WHERE created_by_user_id=? AND created_by_channel=? AND created_by_chat_id=? "
                "GROUP BY project_id ORDER BY project_id",
                (user_id, channel, chat_id),
            ).fetchall()
        for row in rows:
            key = str(row["project_id"]).lower()
            item = projects.setdefault(key, {
                "project_id": key, "name": key, "repo_full_name": "",
            })
            item["repo_full_name"] = row["repo_full_name"] or item["repo_full_name"]
    return sorted(projects.values(), key=lambda p: p["project_id"])


def get_project_logs(
    db_path: str | Path, task_id: str, max_lines: int = 100, *,
    user_id: str | None = None, channel: str = "", chat_id: str = "",
) -> dict[str, Any]:
    task = get_task(db_path, task_id, user_id=user_id, channel=channel, chat_id=chat_id)
    project_id = task.get("project_id") or "imi"
    candidates = sorted(
        BUILD_LOGS.glob(f"{project_id}-*.log"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ) if BUILD_LOGS.is_dir() else []
    if not candidates:
        return {"task_id": task_id, "project_id": project_id, "log": None, "lines": []}
    path = candidates[0]
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
    return {"task_id": task_id, "project_id": project_id, "log": path.name, "lines": lines}


def _chief_identity_path() -> Path:
    return BASE / "telegram-chief.json"


def is_chief(user_id: str, channel: str, chat_id: str) -> bool:
    try:
        data = json.loads(_chief_identity_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    expected = (str(data.get("user_id", "")), str(data.get("channel", "")), str(data.get("chat_id", "")))
    actual = (str(user_id), str(channel), str(chat_id))
    return all(hmac.compare_digest(a, b) for a, b in zip(expected, actual))


def _require_chief(user_id: str, channel: str, chat_id: str) -> None:
    if channel != "telegram" or not is_chief(user_id, channel, chat_id):
        raise FactoryAPIError("chief_authorization_required", "Chief authorization is required", 403)


def bootstrap_chief() -> dict[str, Any]:
    if _chief_identity_path().exists():
        raise FactoryAPIError("chief_already_registered", "Chief identity is already registered", 409)
    path = BASE / "telegram-chief-registration.json"
    code = secrets.token_urlsafe(24)
    payload = {
        "code_sha256": hashlib.sha256(code.encode()).hexdigest(),
        "expires_at": int(time.time()) + 600,
        "created_at": utc_now(),
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)
    return {"registration_code": code, "expires_in_seconds": 600}


def register_chief(code: str, user_id: str, channel: str, chat_id: str) -> dict[str, Any]:
    if not code or not user_id or not chat_id or channel != "telegram":
        raise FactoryAPIError("invalid_registration", "registration details are invalid")
    if _chief_identity_path().exists():
        raise FactoryAPIError("chief_already_registered", "Chief identity is already registered", 409)
    reg_path = BASE / "telegram-chief-registration.json"
    try:
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise FactoryAPIError("registration_not_available", "Chief registration is not available", 403)
    supplied = hashlib.sha256(code.encode()).hexdigest()
    if int(reg.get("expires_at", 0)) < int(time.time()) or not hmac.compare_digest(
        supplied, str(reg.get("code_sha256", ""))
    ):
        raise FactoryAPIError("registration_code_invalid", "registration code is invalid or expired", 403)
    payload = {
        "user_id": str(user_id),
        "channel": "telegram",
        "chat_id": str(chat_id),
        "registered_at": utc_now(),
        "registration_method": "one_time_owner_bootstrap",
    }
    target = _chief_identity_path()
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(target)
    reg_path.unlink(missing_ok=True)
    return {"registered": True, "channel": "telegram"}


def cancel_task(
    db_path: str | Path, task_id: str, *, user_id: str, channel: str,
    chat_id: str, reason: str, expected_version: int | None = None,
) -> dict[str, Any]:
    _require_chief(user_id, channel, chat_id)
    if not reason.strip() or len(reason) > 1000:
        raise FactoryAPIError("reason_required", "a cancellation reason is required")
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if row["stage"] == "CANCELLED":
        return get_task(db_path, task_id)
    if row["stage"] == "READY_FOR_MERGE":
        raise FactoryAPIError("task_not_cancellable", "a released task cannot be cancelled", 409)
    if expected_version is not None and row["version"] != expected_version:
        raise FactoryAPIError("stale_task_version", "task changed; reload before cancellation", 409)
    context = _factory_bridge_context(row, user_id, channel, chat_id)
    evidence = json.loads(row["evidence_json"] or "{}")
    evidence["cancellation"] = {"reason": reason.strip(), "channel": channel, "at": utc_now()}
    _engine_transition(
        db_path, task_id, "CANCELLED", "chief", "Chief",
        {**evidence, "reason": reason.strip()}, row["version"], context,
    )
    _append_bridge_audit(
        db_path, task_id, "Chief", "chief", "TASK_CANCELLED",
        {"reason": reason.strip(), "channel": channel},
    )
    return get_task(db_path, task_id)

def retry_task(
    db_path: str | Path, task_id: str, *, user_id: str, channel: str,
    chat_id: str, reason: str, target_stage: str = "INTAKE",
    expected_version: int | None = None,
) -> dict[str, Any]:
    _require_chief(user_id, channel, chat_id)
    if target_stage not in RETRY_TARGETS:
        raise FactoryAPIError("invalid_retry_target", "retry target is not allowed")
    if not reason.strip() or len(reason) > 1000:
        raise FactoryAPIError("reason_required", "a retry reason is required")
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if row["stage"] != "BLOCKED":
        raise FactoryAPIError("task_not_blocked", "only BLOCKED tasks can be retried", 409)
    if expected_version is not None and row["version"] != expected_version:
        raise FactoryAPIError("stale_task_version", "task changed; reload before retry", 409)
    context = _factory_bridge_context(row, user_id, channel, chat_id)
    evidence = json.loads(row["evidence_json"] or "{}")
    if target_stage == "INDEPENDENT_REVIEW":
        previous = evidence.pop("audit_job", None)
        if isinstance(previous, dict):
            history = evidence.get("previous_audit_jobs")
            if not isinstance(history, list):
                history = []
            history.append(previous)
            evidence["previous_audit_jobs"] = history[-10:]
    evidence["last_retry"] = {
        "reason": reason.strip(), "from": "BLOCKED", "to": target_stage,
        "channel": channel, "at": utc_now(),
    }
    _engine_transition(
        db_path, task_id, target_stage, "chief", "Chief",
        {**evidence, "reason": reason.strip()}, row["version"], context,
        extra_updates={"agent_job_id": None, "agent_job_branch": None},
    )
    return get_task(db_path, task_id)

def approve_task(
    db_path: str | Path, task_id: str, *, user_id: str, channel: str,
    chat_id: str, approval_ref: str, expected_version: int | None = None,
) -> dict[str, Any]:
    _require_chief(user_id, channel, chat_id)
    if not approval_ref.strip() or len(approval_ref) > 200:
        raise FactoryAPIError("approval_reference_required", "approval reference is required")
    with db_connect(db_path) as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise FactoryAPIError("task_not_found", "task not found", 404)
    if row["stage"] == "READY_FOR_MERGE":
        return get_task(db_path, task_id)
    if row["stage"] != "CHIEF_APPROVAL":
        raise FactoryAPIError("task_not_ready_for_approval", "task is not at CHIEF_APPROVAL", 409)
    if expected_version is not None and row["version"] != expected_version:
        raise FactoryAPIError("stale_task_version", "task changed; reload before approval", 409)
    evidence = json.loads(row["evidence_json"] or "{}")
    impl_sha = row["implementation_sha"] or ""
    if (
        not impl_sha
        or evidence.get("design_status") != "PASS"
        or evidence.get("tested_sha") != impl_sha
        or evidence.get("qa_status") != "PASS"
        or evidence.get("reviewed_sha") != impl_sha
        or evidence.get("review_status") not in {"PASS", "PASS_WITH_NOTES"}
        or not evidence.get("reviewer")
        or evidence.get("reviewer") == row["executor"]
        or not evidence.get("test_run_url")
    ):
        raise FactoryAPIError("approval_evidence_incomplete", "independent review and QA evidence must pass on the exact implementation SHA", 409)
    context = _factory_bridge_context(row, user_id, channel, chat_id)
    evidence.update({
        "chief_decision": "APPROVE",
        "approval_ref": approval_ref.strip(),
        "approved_by": "Chief",
        "approved_at": utc_now(),
    })
    _engine_transition(
        db_path, task_id, "READY_FOR_MERGE", "chief", "Chief",
        evidence, row["version"], context,
    )
    return get_task(db_path, task_id)