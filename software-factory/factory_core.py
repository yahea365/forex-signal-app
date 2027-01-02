"""Small, dependency-free orchestration core for a multi-project software factory.

This module manages task intake and lifecycle only. It never executes user-supplied
shell commands. A deployment worker must implement approved build/test/audit steps.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Iterable

STATES = {"queued", "claimed", "building", "testing", "auditing", "blocked", "failed", "completed", "cancelled"}
TRANSITIONS = {
    "queued": {"claimed", "cancelled", "blocked"},
    "claimed": {"building", "queued", "cancelled", "failed"},
    "building": {"testing", "blocked", "failed", "cancelled"},
    "testing": {"auditing", "building", "blocked", "failed", "cancelled"},
    "auditing": {"completed", "building", "blocked", "failed", "cancelled"},
    "blocked": {"queued", "cancelled"},
    "failed": {"queued", "cancelled"},
    "completed": set(), "cancelled": set(),
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def safe_project_id(value: str) -> str:
    if not value or len(value) > 64 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in value):
        raise ValueError("project_id must be 1-64 alphanumeric, dash, or underscore characters")
    return value


def safe_workspace_path(root: Path, relative: str) -> Path:
    if not relative or Path(relative).is_absolute():
        raise ValueError("workspace path must be relative")
    base = root.resolve()
    target = (base / relative).resolve()
    if target != base and base not in target.parents:
        raise ValueError("workspace path escapes project root")
    return target


@dataclass(frozen=True)
class TaskManifest:
    project_id: str
    title: str
    goal: str
    workspace: str
    stages: tuple[str, ...] = ("design", "build", "test", "audit", "deliver")
    priority: int = 3
    requester: str = "telegram"
    idempotency_key: str = ""

    def validate(self) -> "TaskManifest":
        safe_project_id(self.project_id)
        if not self.title.strip() or len(self.title) > 200: raise ValueError("title required (max 200 chars)")
        if not self.goal.strip() or len(self.goal) > 12000: raise ValueError("goal required (max 12000 chars)")
        if self.priority not in range(1, 6): raise ValueError("priority must be 1..5")
        allowed = {"design", "build", "test", "audit", "deliver"}
        if not self.stages or any(s not in allowed for s in self.stages): raise ValueError("invalid stages")
        if len(set(self.stages)) != len(self.stages): raise ValueError("duplicate stages")
        if self.requester not in {"telegram", "web", "api", "operator"}: raise ValueError("invalid requester")
        if self.idempotency_key and len(self.idempotency_key) > 128: raise ValueError("idempotency key too long")
        return self


class FactoryLedger:
    def __init__(self, db_path: str | Path, workspace_root: str | Path):
        self.db_path = Path(db_path)
        self.root = Path(workspace_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        con = sqlite3.connect(self.db_path, timeout=15, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        return con

    def _init_db(self):
        with self._connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS tasks(
              id TEXT PRIMARY KEY, project_id TEXT NOT NULL, title TEXT NOT NULL, goal TEXT NOT NULL,
              workspace TEXT NOT NULL, stages TEXT NOT NULL, priority INTEGER NOT NULL,
              requester TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL, idempotency_key TEXT UNIQUE, lease_until TEXT,
              attempts INTEGER NOT NULL DEFAULT 0, result_json TEXT, error TEXT
            );
            CREATE INDEX IF NOT EXISTS tasks_queue_idx ON tasks(state, priority, created_at);
            CREATE TABLE IF NOT EXISTS events(
              seq INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL REFERENCES tasks(id),
              at TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL, detail_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS events_task_idx ON events(task_id, seq);
            """)

    def _event(self, c, task_id, actor, event, detail):
        c.execute("INSERT INTO events(task_id,at,actor,event,detail_json) VALUES(?,?,?,?,?)",
                  (task_id, utcnow(), actor[:80], event[:80], json.dumps(detail, ensure_ascii=False)))

    def create_task(self, manifest: TaskManifest) -> dict[str, Any]:
        manifest.validate()
        safe_workspace_path(self.root, manifest.workspace)
        task_id = str(uuid.uuid4())
        now = utcnow()
        with self._connect() as c:
            if manifest.idempotency_key:
                row = c.execute("SELECT * FROM tasks WHERE idempotency_key=?", (manifest.idempotency_key,)).fetchone()
                if row: return dict(row)
            c.execute("INSERT INTO tasks(id,project_id,title,goal,workspace,stages,priority,requester,state,created_at,updated_at,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      (task_id,manifest.project_id,manifest.title,manifest.goal,manifest.workspace,json.dumps(manifest.stages),manifest.priority,manifest.requester,"queued",now,now,manifest.idempotency_key or None))
            self._event(c, task_id, manifest.requester, "task_created", {"project_id":manifest.project_id,"stages":manifest.stages})
            return self.get_task(task_id, connection=c)

    def get_task(self, task_id: str, connection=None) -> dict[str, Any]:
        own = connection is None
        c = connection or self._connect()
        try:
            row = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not row: raise KeyError(task_id)
            data = dict(row); data["stages"] = json.loads(data["stages"])
            if data["result_json"]: data["result"] = json.loads(data.pop("result_json"))
            else: data.pop("result_json")
            return data
        finally:
            if own: c.close()

    def list_tasks(self, project_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500: raise ValueError("limit must be 1..500")
        with self._connect() as c:
            rows = c.execute("SELECT id FROM tasks WHERE (? IS NULL OR project_id=?) ORDER BY created_at DESC LIMIT ?", (project_id,project_id,limit)).fetchall()
            return [self.get_task(r["id"], c) for r in rows]

    def claim_next(self, worker: str, lease_seconds: int = 300) -> dict[str, Any] | None:
        if not worker or lease_seconds not in range(30, 3601): raise ValueError("invalid worker or lease")
        now = datetime.now(timezone.utc); until = (now + timedelta(seconds=lease_seconds)).isoformat(timespec="seconds")
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            # Recover expired claims to queue; no task is silently lost on worker crash.
            c.execute("UPDATE tasks SET state='queued',lease_until=NULL,updated_at=? WHERE state='claimed' AND lease_until<?", (utcnow(),now.isoformat()))
            row = c.execute("SELECT id FROM tasks WHERE state='queued' ORDER BY priority ASC,created_at ASC LIMIT 1").fetchone()
            if not row: c.commit(); return None
            tid=row["id"]
            c.execute("UPDATE tasks SET state='claimed',lease_until=?,attempts=attempts+1,updated_at=? WHERE id=? AND state='queued'", (until,utcnow(),tid))
            self._event(c,tid,worker,"task_claimed",{"lease_until":until})
            c.commit()
            return self.get_task(tid)

    def transition(self, task_id: str, state: str, actor: str, detail: dict[str, Any] | None = None) -> dict[str, Any]:
        if state not in STATES: raise ValueError("unknown state")
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT state FROM tasks WHERE id=?",(task_id,)).fetchone()
            if not row: c.rollback(); raise KeyError(task_id)
            old=row["state"]
            if state not in TRANSITIONS[old]: c.rollback(); raise ValueError(f"illegal transition {old} -> {state}")
            c.execute("UPDATE tasks SET state=?,updated_at=?,lease_until=NULL WHERE id=?",(state,utcnow(),task_id))
            self._event(c,task_id,actor,"state_changed",{"from":old,"to":state,**(detail or {})})
            c.commit()
            return self.get_task(task_id)

    def record_result(self, task_id: str, result: dict[str, Any], actor: str = "worker") -> dict[str, Any]:
        # Only structured metadata is accepted; artifact paths must stay within the project root.
        if not isinstance(result,dict) or len(json.dumps(result)) > 100_000: raise ValueError("result must be a bounded JSON object")
        paths=result.get("artifacts",[])
        if not isinstance(paths,list): raise ValueError("artifacts must be a list")
        for p in paths: safe_workspace_path(self.root,str(p))
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT state FROM tasks WHERE id=?",(task_id,)).fetchone()
            if not row: c.rollback(); raise KeyError(task_id)
            if row["state"] not in {"auditing","completed","failed","blocked"}: c.rollback(); raise ValueError("result can only be recorded after build/test stages")
            c.execute("UPDATE tasks SET result_json=?,updated_at=? WHERE id=?",(json.dumps(result,ensure_ascii=False),utcnow(),task_id))
            self._event(c,task_id,actor,"result_recorded",{"artifact_count":len(paths),"keys":sorted(result.keys())})
            c.commit()
            return self.get_task(task_id)

    def events(self, task_id: str) -> list[dict[str, Any]]:
        with self._connect() as c:
            if not c.execute("SELECT 1 FROM tasks WHERE id=?",(task_id,)).fetchone(): raise KeyError(task_id)
            return [dict(r,detail=json.loads(r["detail_json"])) for r in c.execute("SELECT * FROM events WHERE task_id=? ORDER BY seq",(task_id,))]
