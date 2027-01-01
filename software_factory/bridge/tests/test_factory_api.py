from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from software_factory.bridge import factory_api as api


class FactoryAPITestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "factory.db"
        db = sqlite3.connect(self.db_path)
        db.executescript(
            """
            CREATE TABLE tasks (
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
            CREATE TABLE audit (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              task_id TEXT NOT NULL REFERENCES tasks(id),
              actor TEXT NOT NULL,
              role TEXT NOT NULL,
              action TEXT NOT NULL,
              details_json TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE TABLE approvals (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              task_id TEXT NOT NULL REFERENCES tasks(id),
              approver TEXT NOT NULL,
              decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT')),
              evidence_sha TEXT NOT NULL,
              approval_ref TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            """
        )
        db.execute(
            """INSERT INTO tasks
               (id,request_id,title,goal,scope,stage,owner_role,executor,
                implementation_sha,evidence_json,version,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                "legacy-task", "legacy-req-0001", "Legacy IMI task", "Preserve this row",
                "IMI_ONLY", "INTAKE", "project_manager", None, None, "{}", 1,
                "2026-12-31T00:00:00+00:00", "2026-12-31T00:00:00+00:00",
            ),
        )
        db.commit()
        db.close()
        self.migration = api.migrate_multi_project_schema(self.db_path)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def create_task(self, request_id: str = "sales-request-0001") -> dict:
        task, created = api.create_factory_task(
            self.db_path,
            request_id=request_id,
            project_id="sales-app",
            title="Build sales-app",
            goal="Build a sales management application with reports and tests.",
            repo_full_name="yahea365/sales-app",
            user_id="telegram-user-1",
            channel="telegram",
            chat_id="telegram-chat-1",
        )
        self.assertTrue(created)
        return task

    def test_migration_preserves_legacy_rows_and_is_idempotent(self) -> None:
        self.assertTrue(self.migration["migrated"])
        legacy = api.get_task(self.db_path, "legacy-task")
        self.assertEqual(legacy["project_id"], "imi")
        self.assertEqual(legacy["scope"], "IMI_ONLY")
        self.assertEqual(legacy["title"], "Legacy IMI task")
        second = api.migrate_multi_project_schema(self.db_path)
        self.assertEqual(second, {"migrated": False, "reason": "already_current"})

    def test_request_id_replay_requires_identical_payload(self) -> None:
        first = self.create_task()
        duplicate, created = api.create_factory_task(
            self.db_path,
            request_id="sales-request-0001",
            project_id="sales-app",
            title="Build sales-app",
            goal="Build a sales management application with reports and tests.",
            repo_full_name="yahea365/sales-app",
            user_id="telegram-user-1",
            channel="telegram",
            chat_id="telegram-chat-1",
        )
        self.assertFalse(created)
        self.assertEqual(duplicate["id"], first["id"])

        with self.assertRaises(api.FactoryAPIError) as raised:
            api.create_factory_task(
                self.db_path,
                request_id="sales-request-0001",
                project_id="other-app",
                title="Different request",
                goal="This is not the original request.",
                repo_full_name="yahea365/other-app",
                user_id="telegram-user-1",
                channel="telegram",
                chat_id="telegram-chat-1",
            )
        self.assertEqual(raised.exception.code, "request_id_conflict")
        self.assertEqual(raised.exception.status, 409)

    def test_agent_job_cannot_replace_an_active_job(self) -> None:
        task = self.create_task()
        job_id = str(uuid.uuid4())
        branch = f"agent-job/{job_id}"
        first = api.attach_agent_job(
            self.db_path, task["id"], agent_job_id=job_id, branch=branch,
            user_id="telegram-user-1", channel="telegram", chat_id="telegram-chat-1",
        )
        version_after_attach = first["version"]

        replay = api.attach_agent_job(
            self.db_path, task["id"], agent_job_id=job_id, branch=branch,
            user_id="telegram-user-1", channel="telegram", chat_id="telegram-chat-1",
        )
        self.assertEqual(replay["agent_job_id"], job_id)
        self.assertEqual(replay["version"], version_after_attach)

        other_id = str(uuid.uuid4())
        with self.assertRaises(api.FactoryAPIError) as raised:
            api.attach_agent_job(
                self.db_path, task["id"], agent_job_id=other_id,
                branch=f"agent-job/{other_id}",
                user_id="telegram-user-1", channel="telegram", chat_id="telegram-chat-1",
            )
        self.assertEqual(raised.exception.code, "agent_job_already_attached")
        current = api.get_task(self.db_path, task["id"])
        self.assertEqual(current["agent_job_id"], job_id)

    def test_implementation_audit_and_chief_approval_complete_with_exact_sha(self) -> None:
        task = self.create_task()
        implementation_job = str(uuid.uuid4())
        implementation_branch = f"agent-job/{implementation_job}"
        api.attach_agent_job(
            self.db_path, task["id"], agent_job_id=implementation_job,
            branch=implementation_branch, user_id="telegram-user-1",
            channel="telegram", chat_id="telegram-chat-1",
        )
        implementation_sha = "a" * 40
        implementation, duplicate = api.record_agent_completion(
            self.db_path, task["id"], agent_job_id=implementation_job,
            branch=implementation_branch, repo_full_name="yahea365/sales-app",
            exit_code=0, job_role="implementation", base_branch="main",
            head_sha=implementation_sha, has_implementation_changes=True,
            pr_url="https://github.com/yahea365/sales-app/pull/1",
            summary="Implemented the sales management application.",
        )
        self.assertFalse(duplicate)
        self.assertEqual(implementation["stage"], "INDEPENDENT_REVIEW")

        audit_job = str(uuid.uuid4())
        audit_branch = f"agent-job/{audit_job}"
        _, audit_duplicate = api.attach_worker_job(
            self.db_path, task["id"], job_role="audit", agent_job_id=audit_job,
            branch=audit_branch, repo_full_name="yahea365/sales-app",
            user_id="telegram-user-1", channel="telegram", chat_id="telegram-chat-1",
        )
        self.assertFalse(audit_duplicate)
        report = {
            "review_status": "PASS",
            "qa_status": "PASS",
            "reviewed_sha": implementation_sha,
            "tested_sha": implementation_sha,
            "findings": [],
            "commands": ["python -m unittest discover"],
            "results": ["PASS"],
            "blockers": [],
        }
        audit_url = (
            f"https://github.com/yahea365/sales-app/blob/{audit_branch}/"
            f"logs/{audit_job}/audit-report.json"
        )
        audited, audit_duplicate = api.record_agent_completion(
            self.db_path, task["id"], agent_job_id=audit_job,
            branch=audit_branch, repo_full_name="yahea365/sales-app",
            exit_code=0, job_role="audit", head_sha="b" * 40,
            has_implementation_changes=False, report=report,
            test_run_url=audit_url,
        )
        self.assertFalse(audit_duplicate)
        self.assertEqual(audited["stage"], "CHIEF_APPROVAL")

        chief_file = Path(self.temp.name) / "telegram-chief.json"
        chief_file.write_text(
            json.dumps({"user_id": "chief-user", "channel": "telegram", "chat_id": "chief-chat"}),
            encoding="utf-8",
        )
        with patch.object(api, "_chief_identity_path", return_value=chief_file):
            approved = api.approve_task(
                self.db_path, task["id"], user_id="chief-user",
                channel="telegram", chat_id="chief-chat",
                approval_ref="PR-1", expected_version=audited["version"],
            )
        self.assertEqual(approved["stage"], "READY_FOR_MERGE")
        self.assertEqual(approved["implementation_sha"], implementation_sha)

    def test_approval_rejects_incomplete_or_mismatched_evidence(self) -> None:
        task = self.create_task()
        with patch.object(api, "_chief_identity_path", return_value=Path(self.temp.name) / "missing-chief.json"):
            with self.assertRaises(api.FactoryAPIError) as raised:
                api.approve_task(
                    self.db_path, task["id"], user_id="nobody",
                    channel="telegram", chat_id="none",
                    approval_ref="PR-1",
                )
        self.assertEqual(raised.exception.code, "chief_authorization_required")


if __name__ == "__main__":
    unittest.main()
