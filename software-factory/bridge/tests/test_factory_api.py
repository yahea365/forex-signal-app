import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import factory_api
from factory_api import (
    FactoryAPIError, approve_task, attach_agent_job, block_task, cancel_task,
    attach_worker_job, create_factory_task, get_task, list_projects, list_task_events, list_tasks, record_agent_completion,
    migrate_multi_project_schema, retry_task,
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
        columns = {r[1] for r in db.execute("PRAGMA table_info(tasks)")}
        self.assertTrue({
            "repo_full_name", "agent_job_id", "agent_job_branch",
            "created_by_user_id", "created_by_channel", "created_by_chat_id",
        }.issubset(columns))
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

    def test_request_id_conflict_rejects_different_payload(self):
        create_factory_task(
            self.db, request_id="telegram-conflict1", project_id="inventory-app",
            title="Create inventory app", goal="Build inventory app",
        )
        with self.assertRaises(FactoryAPIError) as ctx:
            create_factory_task(
                self.db, request_id="telegram-conflict1", project_id="inventory-app",
                title="Different app", goal="Build something else",
            )
        self.assertEqual(ctx.exception.code, "request_id_conflict")

    def test_concurrent_duplicate_intake_creates_only_one_task(self):
        def create(_):
            return create_factory_task(
                self.db, request_id="telegram-race-1234", project_id="inventory-app",
                title="Create inventory app", goal="Build inventory app",
                user_id="owner-1", channel="telegram", chat_id="chat-1",
            )
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(create, range(4)))
        self.assertEqual(sum(1 for _, created in results if created), 1)
        self.assertEqual(len({task["id"] for task, _ in results}), 1)
        self.assertEqual(len(list_tasks(self.db)), 2)

    def test_task_reads_events_and_project_lists_are_owner_scoped(self):
        owned, _ = create_factory_task(
            self.db, request_id="telegram-owner-001", project_id="owner-one",
            title="Owner one", goal="Private task one", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        other, _ = create_factory_task(
            self.db, request_id="telegram-owner-002", project_id="owner-two",
            title="Owner two", goal="Private task two", user_id="owner-2",
            channel="telegram", chat_id="chat-2",
        )
        visible = list_tasks(
            self.db, user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        self.assertEqual([item["id"] for item in visible], [owned["id"]])
        self.assertEqual(
            [item["project_id"] for item in list_projects(
                self.db, user_id="owner-1", channel="telegram", chat_id="chat-1",
            )],
            ["owner-one"],
        )
        with self.assertRaises(FactoryAPIError) as ctx:
            get_task(self.db, other["id"], user_id="owner-1", channel="telegram", chat_id="chat-1")
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(FactoryAPIError):
            list_task_events(
                self.db, other["id"], user_id="owner-1", channel="telegram", chat_id="chat-1",
            )

    def test_chief_identity_requires_exact_telegram_user_and_chat(self):
        with self._register_test_chief():
            self.assertTrue(factory_api.is_chief("owner-1", "telegram", "chat-1"))
            self.assertFalse(factory_api.is_chief("owner-2", "telegram", "chat-1"))
            self.assertFalse(factory_api.is_chief("owner-1", "telegram", "other-chat"))

    def test_events_are_append_only_and_visible(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-abcdefgh", project_id="imi",
            title="IMI task", goal="Test audit event",
        )
        events = list_task_events(self.db, task["id"])
        self.assertEqual(events[0]["action"], "TASK_CREATED")
        self.assertEqual(events[0]["details"]["project_id"], "imi")

    def _register_test_chief(self):
        chief = Path(self.tmp.name) / "telegram-chief.json"
        chief.write_text(json.dumps({"user_id": "owner-1", "channel": "telegram", "chat_id": "chat-1"}))
        return patch("factory_api._chief_identity_path", return_value=chief)

    def test_cancel_requires_chief_and_writes_audit(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-cancel1", project_id="product-a",
            title="Product A", goal="Cancel test",
        )
        with self._register_test_chief():
            cancelled = cancel_task(
                self.db, task["id"], user_id="owner-1", channel="telegram",
                chat_id="chat-1", reason="Owner cancelled",
            )
        self.assertEqual(cancelled["stage"], "CANCELLED")
        self.assertEqual(list_task_events(self.db, task["id"])[0]["action"], "TASK_CANCELLED")

    def test_retry_only_unblocks_a_blocked_task(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-retry1", project_id="product-b",
            title="Product B", goal="Retry test",
        )
        db = sqlite3.connect(self.db)
        db.execute("UPDATE tasks SET stage='BLOCKED' WHERE id=?", (task["id"],))
        db.commit()
        db.close()
        with self._register_test_chief():
            retried = retry_task(
                self.db, task["id"], user_id="owner-1", channel="telegram",
                chat_id="chat-1", reason="Fix the blocker", target_stage="IMPLEMENTATION",
            )
        self.assertEqual(retried["stage"], "IMPLEMENTATION")

    def test_approval_requires_matching_review_and_qa_evidence(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-approve1", project_id="product-c",
            title="Product C", goal="Approval test",
        )
        sha = "a" * 40
        evidence = {
            "tested_sha": sha, "qa_status": "PASS",
            "design_status": "PASS", "reviewed_sha": sha, "review_status": "PASS",
            "reviewer": "Independent Reviewer", "test_run_url": "https://github.com/example/run/1",
        }
        db = sqlite3.connect(self.db)
        db.execute(
            "UPDATE tasks SET stage='CHIEF_APPROVAL',implementation_sha=?,evidence_json=? WHERE id=?",
            (sha, json.dumps(evidence), task["id"]),
        )
        db.commit()
        db.close()
        with self._register_test_chief():
            approved = approve_task(
                self.db, task["id"], user_id="owner-1", channel="telegram",
                chat_id="chat-1", approval_ref="telegram-owner-approval-1",
            )
        self.assertEqual(approved["stage"], "READY_FOR_MERGE")
        db = sqlite3.connect(self.db)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM approvals WHERE task_id=?", (task["id"],)).fetchone()[0], 1)
        db.close()

    def test_agent_job_attach_is_correlated_to_task_creator(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-agent-job1", project_id="product-job",
            title="Agent job", goal="Attach job", repo_full_name="yahea365/product-job",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        job_id = "12345678-1234-1234-1234-123456789abc"
        attached = attach_agent_job(
            self.db, task["id"], agent_job_id=job_id, branch=f"agent-job/{job_id}",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        self.assertEqual(attached["agent_job_id"], job_id)
        self.assertEqual(attached["repo_full_name"], "yahea365/product-job")
        self.assertEqual(attached["stage"], "SPECIFICATION")
        self.assertEqual(attached["owner_role"], "architect")
        self.assertEqual(list_task_events(self.db, task["id"])[0]["action"], "AGENT_JOB_ATTACHED")

    def test_agent_completion_moves_success_to_independent_review_and_is_idempotent(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-complete1", project_id="product-complete",
            title="Product completion", goal="Complete the implementation",
            repo_full_name="yahea365/product-complete", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        job_id = "12345678-1234-1234-1234-123456789abc"
        branch = f"agent-job/{job_id}"
        attach_agent_job(
            self.db, task["id"], agent_job_id=job_id, branch=branch,
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        sha = "b" * 40
        kwargs = dict(
            agent_job_id=job_id, branch=branch, repo_full_name="yahea365/product-complete",
            exit_code=0, head_sha=sha, has_implementation_changes=True, design_evidence=True,
            pr_url="https://github.com/yahea365/product-complete/pull/7",
            summary="Implementation completed with tests.",
        )
        completed, duplicate = record_agent_completion(self.db, task["id"], **kwargs)
        self.assertFalse(duplicate)
        self.assertEqual(completed["stage"], "INDEPENDENT_REVIEW")
        self.assertEqual(completed["owner_role"], "reviewer")
        self.assertEqual(completed["implementation_sha"], sha)
        self.assertEqual(completed["evidence"]["implementation_pr_url"], kwargs["pr_url"])
        same, duplicate = record_agent_completion(self.db, task["id"], **kwargs)
        self.assertTrue(duplicate)
        self.assertEqual(same["version"], completed["version"])
        events = list_task_events(self.db, task["id"])
        self.assertEqual(sum(e["action"] == "AGENT_IMPLEMENTATION_COMPLETED" for e in events), 1)

    def test_audit_worker_must_be_attached_by_task_owner_and_is_idempotent(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-audit1", project_id="product-audit",
            title="Audit product", goal="Build then audit",
            repo_full_name="yahea365/product-audit", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        impl_id = "52345678-1234-1234-1234-123456789abc"
        attach_agent_job(
            self.db, task["id"], agent_job_id=impl_id, branch=f"agent-job/{impl_id}",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        implementation_sha = "d" * 40
        implementation, _ = record_agent_completion(
            self.db, task["id"], agent_job_id=impl_id, branch=f"agent-job/{impl_id}",
            repo_full_name="yahea365/product-audit", exit_code=0,
            head_sha=implementation_sha, has_implementation_changes=True, design_evidence=True,
            pr_url="https://github.com/yahea365/product-audit/pull/9",
        )
        audit_id = "62345678-1234-1234-1234-123456789abc"
        audit_branch = f"agent-job/{audit_id}"
        attached, duplicate = attach_worker_job(
            self.db, task["id"], job_role="audit", agent_job_id=audit_id,
            branch=audit_branch, repo_full_name="yahea365/product-audit",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        self.assertFalse(duplicate)
        self.assertEqual(attached["stage"], "INDEPENDENT_REVIEW")
        same, duplicate = attach_worker_job(
            self.db, task["id"], job_role="audit", agent_job_id=audit_id,
            branch=audit_branch, repo_full_name="yahea365/product-audit",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        self.assertTrue(duplicate)

    def test_independent_audit_and_qa_completion_moves_to_chief_approval(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-audit2", project_id="product-audit-pass",
            title="Audit pass", goal="Pass audit and QA",
            repo_full_name="yahea365/product-audit-pass", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        impl_id = "72345678-1234-1234-1234-123456789abc"
        attach_agent_job(
            self.db, task["id"], agent_job_id=impl_id, branch=f"agent-job/{impl_id}",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        impl_sha = "e" * 40
        task, _ = record_agent_completion(
            self.db, task["id"], agent_job_id=impl_id, branch=f"agent-job/{impl_id}",
            repo_full_name="yahea365/product-audit-pass", exit_code=0,
            head_sha=impl_sha, has_implementation_changes=True, design_evidence=True,
            pr_url="https://github.com/yahea365/product-audit-pass/pull/10",
        )
        audit_id = "82345678-1234-1234-1234-123456789abc"
        audit_branch = f"agent-job/{audit_id}"
        attach_worker_job(
            self.db, task["id"], job_role="audit", agent_job_id=audit_id,
            branch=audit_branch, repo_full_name="yahea365/product-audit-pass",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        report = {
            "schema_version": 1, "design_status": "PASS", "reviewed_sha": impl_sha, "tested_sha": impl_sha,
            "review_status": "PASS", "qa_status": "PASS", "summary": "Review and tests passed.",
            "findings": [], "blockers": [], "commands": ["python -m unittest"],
            "results": [{"command": "python -m unittest", "status": "PASS"}],
        }
        report_url = f"https://github.com/yahea365/product-audit-pass/blob/{audit_branch}/logs/{audit_id}/audit-report.json"
        completed, duplicate = record_agent_completion(
            self.db, task["id"], agent_job_id=audit_id, branch=audit_branch,
            repo_full_name="yahea365/product-audit-pass", exit_code=0,
            job_role="audit", head_sha="f" * 40, has_implementation_changes=False,
            report=report, test_run_url=report_url,
        )
        self.assertFalse(duplicate)
        self.assertEqual(completed["stage"], "CHIEF_APPROVAL")
        self.assertEqual(completed["evidence"]["reviewer"], audit_id)
        self.assertEqual(completed["evidence"]["reviewed_sha"], impl_sha)
        self.assertEqual(completed["evidence"]["tested_sha"], impl_sha)
        self.assertEqual(completed["evidence"]["qa_status"], "PASS")
        with self._register_test_chief():
            approved = approve_task(
                self.db, task["id"], user_id="owner-1", channel="telegram",
                chat_id="chat-1", approval_ref="audit-qa-chief-approval",
            )
        self.assertEqual(approved["stage"], "READY_FOR_MERGE")

    def test_audit_worker_cannot_modify_source_or_report_wrong_sha(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-audit3", project_id="product-audit-fail",
            title="Audit fail", goal="Reject unsafe audit",
            repo_full_name="yahea365/product-audit-fail", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        impl_id = "92345678-1234-1234-1234-123456789abc"
        attach_agent_job(
            self.db, task["id"], agent_job_id=impl_id, branch=f"agent-job/{impl_id}",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        impl_sha = "a" * 40
        task, _ = record_agent_completion(
            self.db, task["id"], agent_job_id=impl_id, branch=f"agent-job/{impl_id}",
            repo_full_name="yahea365/product-audit-fail", exit_code=0,
            head_sha=impl_sha, has_implementation_changes=True, design_evidence=True,
            pr_url="https://github.com/yahea365/product-audit-fail/pull/11",
        )
        audit_id = "a2345678-1234-1234-1234-123456789abc"
        audit_branch = f"agent-job/{audit_id}"
        attach_worker_job(
            self.db, task["id"], job_role="audit", agent_job_id=audit_id,
            branch=audit_branch, repo_full_name="yahea365/product-audit-fail",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        report = {
            "reviewed_sha": impl_sha, "tested_sha": impl_sha,
            "review_status": "PASS", "qa_status": "PASS",
            "findings": [], "blockers": [], "commands": ["test"],
            "results": [{"command": "test", "status": "PASS"}],
        }
        report_url = f"https://github.com/yahea365/product-audit-fail/blob/{audit_branch}/logs/{audit_id}/audit-report.json"
        blocked, _ = record_agent_completion(
            self.db, task["id"], agent_job_id=audit_id, branch=audit_branch,
            repo_full_name="yahea365/product-audit-fail", exit_code=0,
            job_role="audit", head_sha="b" * 40, has_implementation_changes=True,
            report=report, test_run_url=report_url,
        )
        self.assertEqual(blocked["stage"], "BLOCKED")

    def test_implementation_without_required_design_documents_is_blocked(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-design-missing", project_id="product-design-missing",
            title="Missing design", goal="Must include design docs",
            repo_full_name="yahea365/product-design-missing", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        job_id = "b2345678-1234-1234-1234-123456789abc"
        attach_agent_job(
            self.db, task["id"], agent_job_id=job_id, branch=f"agent-job/{job_id}",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        blocked, _ = record_agent_completion(
            self.db, task["id"], agent_job_id=job_id, branch=f"agent-job/{job_id}",
            repo_full_name="yahea365/product-design-missing", exit_code=0,
            head_sha="c" * 40, has_implementation_changes=True, design_evidence=False,
            pr_url="https://github.com/yahea365/product-design-missing/pull/12",
        )
        self.assertEqual(blocked["stage"], "BLOCKED")
        self.assertIn("design documents", blocked["evidence"]["last_error"])

    def test_agent_completion_failure_blocks_task(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-complete2", project_id="product-failed",
            title="Failed product", goal="Fail the implementation",
            repo_full_name="yahea365/product-failed", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        job_id = "22345678-1234-1234-1234-123456789abc"
        branch = f"agent-job/{job_id}"
        attach_agent_job(
            self.db, task["id"], agent_job_id=job_id, branch=branch,
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        failed, duplicate = record_agent_completion(
            self.db, task["id"], agent_job_id=job_id, branch=branch,
            repo_full_name="yahea365/product-failed", exit_code=1,
            error_message="unit tests failed",
        )
        self.assertFalse(duplicate)
        self.assertEqual(failed["stage"], "BLOCKED")
        self.assertIn("unit tests failed", failed["evidence"]["last_error"])

    def test_agent_completion_rejects_stale_or_mismatched_job(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-complete3", project_id="product-stale",
            title="Stale product", goal="Reject stale completion",
            repo_full_name="yahea365/product-stale", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        job_id = "32345678-1234-1234-1234-123456789abc"
        attach_agent_job(
            self.db, task["id"], agent_job_id=job_id, branch=f"agent-job/{job_id}",
            user_id="owner-1", channel="telegram", chat_id="chat-1",
        )
        with self.assertRaises(FactoryAPIError) as ctx:
            record_agent_completion(
                self.db, task["id"], agent_job_id="42345678-1234-1234-1234-123456789abc",
                branch="agent-job/42345678-1234-1234-1234-123456789abc",
                repo_full_name="yahea365/product-stale", exit_code=0,
                head_sha="c" * 40, has_implementation_changes=True,
                pr_url="https://github.com/yahea365/product-stale/pull/8",
            )
        self.assertEqual(ctx.exception.code, "agent_job_mismatch")

    def test_agent_job_attach_rejects_another_telegram_user(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-agent-job2", project_id="product-job2",
            title="Agent job", goal="Attach job", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        job_id = "12345678-1234-1234-1234-123456789abc"
        with self.assertRaises(FactoryAPIError) as ctx:
            attach_agent_job(
                self.db, task["id"], agent_job_id=job_id, branch=f"agent-job/{job_id}",
                user_id="other-user", channel="telegram", chat_id="other-chat",
            )
        self.assertEqual(ctx.exception.code, "task_owner_required")

    def test_task_creator_can_mark_agent_launch_failure_blocked(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-block1", project_id="product-block",
            title="Blocked job", goal="Launch failure", user_id="owner-1",
            channel="telegram", chat_id="chat-1",
        )
        blocked = block_task(
            self.db, task["id"], user_id="owner-1", channel="telegram",
            chat_id="chat-1", reason="Docker launch failed",
        )
        self.assertEqual(blocked["stage"], "BLOCKED")

    def test_chief_actions_require_registered_identity(self):
        task, _ = create_factory_task(
            self.db, request_id="telegram-abcdefgh", project_id="imi",
            title="IMI task", goal="Test cancellation",
        )
        missing_identity = Path(self.tmp.name) / "missing-chief.json"
        with patch("factory_api._chief_identity_path", return_value=missing_identity):
            with self.assertRaises(FactoryAPIError) as ctx:
                cancel_task(
                    self.db, task["id"], user_id="u1", channel="telegram",
                    chat_id="c1", reason="stop",
                )
        self.assertEqual(ctx.exception.code, "chief_authorization_required")


if __name__ == "__main__":
    unittest.main()
