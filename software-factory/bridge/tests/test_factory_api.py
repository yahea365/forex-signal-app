import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory_api import (
    FactoryAPIError, approve_task, cancel_task, create_factory_task,
    list_task_events, list_tasks, migrate_multi_project_schema,
    retry_task,
)


def make_db(path: Path):
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE tasks (
      id TEXT PRIMARY KEY, request_id TEXT, title TEXT NOT NULL, goal TEXT NOT NULL,
      scope TEXT NOT NULL CHECK(scope='IMI_ONLY'), stage TEXT NOT NULL,
      owner_role TEXT NOT NULL, executor TEXT, implementation_sha TEXT,
      evidence_json TEXT NOT NULL DEFAULT '{}', version INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL REFERENCES tasks(id),
      actor TEXT NOT NULL, role TEXT NOT NULL, action TEXT NOT NULL,
      details_json TEXT NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE approvals (
      id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL REFERENCES tasks(id),
      approver TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT')),
      evidence_sha TEXT NOT NULL, approval_ref TEXT NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
    CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
    """)
    db.execute(
      "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
      ("legacy-1", "legacy-request-1", "legacy", "legacy goal", "IMI_ONLY",
       "INTAKE", "project_manager", None, None, "{}", 1, "2026-01-01T00:00:00+00:00",
       "2026-01-01T00:00:00+00:00"),
    )
    db.commit()
    db.close()


class FactoryAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "factory.db"
        make_db(self.db)
        result = migrate_multi_project_schema(self.db)
        self.assertTrue(result["migrated"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_migration_preserves_legacy_rows_and_foreign_keys(self):
        db = sqlite3.connect(self.db)
        row = db.execute("SELECT scope,project_id FROM tasks WHERE id='legacy-1'").fetchone()
        self.assertEqual(row, ("IMI_ONLY", "imi"))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name='tasks'").fetchone()[0]
        self.assertIn("FACTORY_PROJECT", sql)
        db.close()

    def test_multi_project_task_creation_is_idempotent(self):
        task, created = create_factory_task(
            self.db, request_id="telegram-12345678", project_id="inventory-app",
            title="Create inventory app", goal="Build a small inventory app",
        )
        self.assertTrue(created)
        self.assertEqual(task["project_id"], "inventory-app")
        self.assertEqual(task["scope"], "FACTORY_PROJECT")
        same, created_again = create_factory_task(
            self.db, request_id="telegram-12345678", project_id="inventory-app",
            title="Create inventory app", goal="Build a small inventory app",
        )
        self.assertFalse(created_again)
        self.assertEqual(same["id"], task["id"])

    def test_invalid_project_rejected(self):
        with self.assertRaises(FactoryAPIError):
            create_factory_task(
                self.db, request_id="telegram-12345678", project_id="../escape",
                title="x", goal="y",
            )

    def test_events_are_append_only_and_visible(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-abcdefgh", project_id="imi",
            title="IMI task", goal="Test audit event",
        )
        events = list_task_events(self.db, task["id"])
        self.assertEqual(events[0]["action"], "TASK_CREATED")
        self.assertEqual(events[0]["details"]["project_id"], "imi")

    def test_chief_actions_require_registered_identity(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-abcdefgh", project_id="imi",
            title="IMI task", goal="Test cancellation",
        )
        with self.assertRaises(FactoryAPIError) as ctx:
            cancel_task(
                self.db, task["id"], user_id="u1", channel="telegram",
                chat_id="c1", reason="stop",
            )
        self.assertEqual(ctx.exception.code, "chief_authorization_required")


if __name__ == "__main__":
    unittest.main()
