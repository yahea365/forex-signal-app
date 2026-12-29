import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .engine import (
    FactoryError, audit_count, create_task, get_task, init_db, list_tasks, transition_task,
)


class FactoryV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "factory.db"
        init_db(self.db)
        self.task = create_task(self.db, "Test task", "Validate secure state machine")

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_task_is_imi_only_and_audited(self):
        task = get_task(self.db, self.task)
        self.assertEqual(task["scope"], "IMI_ONLY")
        self.assertEqual(task["stage"], "INTAKE")
        self.assertEqual(audit_count(self.db, self.task), 1)

    def test_request_id_is_idempotent(self):
        first = create_task(self.db, "Idempotent", "Same request", request_id="IMI-REQ-0001")
        second = create_task(self.db, "Different title", "Duplicate request", request_id="IMI-REQ-0001")
        self.assertEqual(first, second)
        self.assertEqual(len(list_tasks(self.db)), 2)

    def test_invalid_jump_is_rejected(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "READY_FOR_MERGE", "chief", "Chief", {"chief_decision": "APPROVE"})

    def test_role_spoof_does_not_authorize_chief(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "SPECIFICATION", "chief", "Chief", {"reason": "spoof"})

    def test_project_manager_can_start_specification(self):
        transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Popebot", {"acceptance": ["test"]})
        self.assertEqual(get_task(self.db, self.task)["stage"], "SPECIFICATION")

    def test_stale_version_is_rejected(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Popebot", {}, expected_version=99)

    def test_chief_requires_authenticated_owner_event(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "SPECIFICATION", "chief", "Chief", {"reason": "test"})

    def test_full_path_requires_sha_bound_review_and_qa(self):
        transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Popebot", {})
        transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "abcdef1"})
        event_file = Path(self.tmp.name) / "event.json"
        event_file.write_text('{"sender":{"login":"yahea365"},"issue":{"user":{"login":"yahea365"}},"comment":{"user":{"login":"yahea365"}}}')
        env = {
            "GITHUB_REPOSITORY": "yahea365/forex-signal-app",
            "GITHUB_ACTOR": "yahea365",
            "IMI_FACTORY_CHIEF_APPROVAL": "OWNER_EVENT_VERIFIED",
            "GITHUB_EVENT_PATH": str(event_file),
        }
        with patch.dict(os.environ, env):
            transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "abcdef1", "approval_ref": "issue-comment-123"})
        transition_task(self.db, self.task, "INDEPENDENT_REVIEW", "executor", "Popebot", {"implementation_sha": "123456789"})
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "TESTING", "engineering_reviewer", "Qwen", {"reviewed_sha": "wrongsha", "reviewer": "Qwen", "review_status": "PASS"})
        transition_task(self.db, self.task, "TESTING", "engineering_reviewer", "Qwen", {"reviewed_sha": "123456789", "reviewer": "Qwen", "review_status": "PASS"})
        transition_task(self.db, self.task, "CHIEF_APPROVAL", "quality_assurance", "Independent QA", {"tested_sha": "123456789", "qa_status": "PASS", "test_run_url": "https://github.com/example/run/1"})
        with patch.dict(os.environ, env):
            transition_task(self.db, self.task, "READY_FOR_MERGE", "chief", "Chief", {"chief_decision": "APPROVE", "approval_ref": "issue-comment-456", "reviewed_sha": "123456789", "qa_status": "PASS"})
        self.assertEqual(get_task(self.db, self.task)["stage"], "READY_FOR_MERGE")

    def test_audit_is_append_only(self):
        import sqlite3
        with sqlite3.connect(self.db) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE audit SET action='tampered' WHERE task_id=?", (self.task,))


if __name__ == "__main__":
    unittest.main()
