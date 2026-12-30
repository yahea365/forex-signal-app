import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from .engine import (
    FactoryError, audit_count, create_task, get_task, get_task_by_request_id, init_db, list_tasks, rebind_implementation_sha, transition_task,
)


class FactoryV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "factory.db"
        init_db(self.db)
        self.task = create_task(self.db, "Test task", "Validate secure state machine")

    def tearDown(self):
        self.tmp.cleanup()

    @contextmanager
    def role_event(self, role, marker):
        event_file = self.root / "event.json"
        event_file.write_text(json.dumps({
            "sender": {"login": "yahea365"},
            "head_commit": {"message": marker},
        }), encoding="utf-8")
        env = {
            "GITHUB_REPOSITORY": "yahea365/forex-signal-app",
            "GITHUB_ACTOR": "yahea365",
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_EVENT_PATH": str(event_file),
            "IMI_FACTORY_ROLE_CONTEXT": role,
            "IMI_FACTORY_ACTOR": {
                "project_manager": "Bounded Factory Orchestrator",
                "architect": "ChatGPT",
                "executor": "Bounded Factory Executor",
                "engineering_reviewer": "Independent Engineering Reviewer",
                "quality_assurance": "Independent QA",
            }[role],
        }
        with patch.dict(os.environ, env):
            yield

    @contextmanager
    def chief_event(self):
        event_file = self.root / "chief-event.json"
        event_file.write_text(json.dumps({
            "sender": {"login": "yahea365"},
            "issue": {"user": {"login": "yahea365"}},
            "comment": {"user": {"login": "yahea365"}, "body": "/imi factory approve"},
        }), encoding="utf-8")
        env = {
            "GITHUB_REPOSITORY": "yahea365/forex-signal-app",
            "GITHUB_ACTOR": "yahea365",
            "GITHUB_EVENT_NAME": "issue_comment",
            "GITHUB_EVENT_PATH": str(event_file),
            "IMI_FACTORY_CHIEF_APPROVAL": "OWNER_EVENT_VERIFIED",
        }
        with patch.dict(os.environ, env):
            yield

    @contextmanager
    def chief_push_event(self, marker):
        event_file = self.root / "chief-push-event.json"
        event_file.write_text(json.dumps({
            "sender": {"login": "yahea365"},
            "ref": "refs/heads/imi/popebot-qwen-workbench",
            "head_commit": {"message": marker},
        }), encoding="utf-8")
        env = {
            "GITHUB_REPOSITORY": "yahea365/forex-signal-app",
            "GITHUB_ACTOR": "yahea365",
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_EVENT_PATH": str(event_file),
            "IMI_FACTORY_CHIEF_APPROVAL": "OWNER_EVENT_VERIFIED",
        }
        with patch.dict(os.environ, env):
            yield

    def test_create_task_is_imi_only_and_gateway_attributed(self):
        task = get_task(self.db, self.task)
        self.assertEqual(task["scope"], "IMI_ONLY")
        self.assertEqual(task["stage"], "INTAKE")
        self.assertEqual(audit_count(self.db, self.task), 1)
        with sqlite3.connect(self.db) as db:
            actor, role = db.execute(
                "SELECT actor,role FROM audit WHERE task_id=?", (self.task,)
            ).fetchone()
        self.assertEqual(actor, "IMI Gateway")
        self.assertEqual(role, "gateway_intake")

    def test_request_id_is_idempotent(self):
        first = create_task(self.db, "Idempotent", "Same request", request_id="IMI-REQ-0001")
        second = create_task(self.db, "Different title", "Duplicate request", request_id="IMI-REQ-0001")
        self.assertEqual(first, second)
        self.assertEqual(len(list_tasks(self.db)), 2)

    def test_task_can_be_resolved_by_stable_request_id(self):
        task_id = create_task(self.db, "Request lookup", "Resolve by stable request id", request_id="IMI-REQ-LOOKUP-01")
        task = get_task_by_request_id(self.db, "IMI-REQ-LOOKUP-01")
        self.assertEqual(task["id"], task_id)
        self.assertEqual(task["request_id"], "IMI-REQ-LOOKUP-01")
        with self.assertRaises(FactoryError):
            get_task_by_request_id(self.db, "IMI-REQ-MISSING-01")

    def test_invalid_jump_is_rejected(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "READY_FOR_MERGE", "chief", "Chief", {"chief_decision": "APPROVE"})

    def test_role_spoof_is_rejected_without_runner_event(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {"acceptance": ["test"]})

    def test_project_manager_can_start_specification_only_with_bound_event(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {"acceptance": ["test"]})
        self.assertEqual(get_task(self.db, self.task)["stage"], "SPECIFICATION")

    def test_actor_attribution_cannot_be_spoofed(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            with self.assertRaises(FactoryError):
                transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Chief", {})
        with self.chief_event():
            with self.assertRaises(FactoryError):
                transition_task(self.db, self.task, "BLOCKED", "chief", "Bounded Factory Executor", {"reason": "spoof test"})

    def test_stale_version_is_rejected(self):
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {}, expected_version=99)

    def test_chief_can_approve_implementation_only_with_explicit_owner_push_marker(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_APPROVE_IMPLEMENTATION"):
            transition_task(
                self.db, self.task, "IMPLEMENTATION", "chief", "Chief",
                {"architecture_sha": "a" * 40, "approval_ref": "commit:owner-approval"},
            )
        self.assertEqual(get_task(self.db, self.task)["stage"], "IMPLEMENTATION")

    def test_chief_push_without_explicit_approval_marker_is_rejected(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.chief_push_event("ordinary documentation update"):
            with self.assertRaises(FactoryError):
                transition_task(
                    self.db, self.task, "IMPLEMENTATION", "chief", "Chief",
                    {"architecture_sha": "a" * 40, "approval_ref": "commit:not-approved"},
                )

    def test_chief_release_approval_requires_exact_review_and_qa_tree(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_APPROVE_IMPLEMENTATION"):
            transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "a" * 40, "approval_ref": "commit:implementation-approval"})
        with self.role_event("executor", "IMI_CMD: FACTORY_TASK_EXECUTE"):
            transition_task(self.db, self.task, "INDEPENDENT_REVIEW", "executor", "Bounded Factory Executor", {"implementation_sha": "b" * 40})
        with self.role_event("engineering_reviewer", "IMI_CMD: FACTORY_TASK_ENGINEERING_REVIEW"):
            transition_task(self.db, self.task, "TESTING", "engineering_reviewer", "Independent Engineering Reviewer", {"reviewed_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS"})
        with self.role_event("quality_assurance", "IMI_CMD: FACTORY_TASK_QA"):
            transition_task(self.db, self.task, "CHIEF_APPROVAL", "quality_assurance", "Independent QA", {"tested_sha": "b" * 40, "reviewed_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS", "qa_status": "PASS", "test_run_url": "https://github.com/run/2"})
        release_evidence = {"chief_decision": "APPROVE", "approval_ref": "commit:release-approval", "reviewed_sha": "b" * 40, "tested_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS", "qa_status": "PASS"}
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_APPROVE_RELEASE"):
            transition_task(self.db, self.task, "READY_FOR_MERGE", "chief", "Chief", release_evidence)
        self.assertEqual(get_task(self.db, self.task)["stage"], "READY_FOR_MERGE")

    def test_chief_requires_authenticated_owner_event(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.assertRaises(FactoryError):
            transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "a" * 40, "approval_ref": "fake"})

    def test_full_path_requires_sha_bound_review_and_qa(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.chief_event():
            with self.assertRaises(FactoryError):
                transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "short", "approval_ref": "issue-comment-short"})
            transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "a" * 40, "approval_ref": "issue-comment-123"})
        with self.role_event("executor", "IMI_CMD: FACTORY_TASK_EXECUTE"):
            with self.assertRaises(FactoryError):
                transition_task(self.db, self.task, "INDEPENDENT_REVIEW", "executor", "Bounded Factory Executor", {"implementation_sha": "short"})
            transition_task(self.db, self.task, "INDEPENDENT_REVIEW", "executor", "Bounded Factory Executor", {"implementation_sha": "b" * 40})
        with self.assertRaises(FactoryError):
            with self.role_event("engineering_reviewer", "IMI_CMD: FACTORY_TASK_ENGINEERING_REVIEW"):
                transition_task(self.db, self.task, "TESTING", "engineering_reviewer", "Independent Engineering Reviewer", {"reviewed_sha": "wrongsha", "reviewer": "Independent Engineering Reviewer", "review_status": "PASS"})
        with self.role_event("engineering_reviewer", "IMI_CMD: FACTORY_TASK_ENGINEERING_REVIEW"):
            transition_task(self.db, self.task, "TESTING", "engineering_reviewer", "Independent Engineering Reviewer", {"reviewed_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS"})
        with self.role_event("quality_assurance", "IMI_CMD: FACTORY_TASK_QA"):
            transition_task(self.db, self.task, "CHIEF_APPROVAL", "quality_assurance", "Independent QA", {"tested_sha": "b" * 40, "reviewed_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS", "qa_status": "PASS", "test_run_url": "https://github.com/example/run/1"})
        with self.chief_event():
            transition_task(self.db, self.task, "READY_FOR_MERGE", "chief", "Chief", {"chief_decision": "APPROVE", "approval_ref": "issue-comment-456", "reviewed_sha": "b" * 40, "tested_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS", "qa_status": "PASS"})
        self.assertEqual(get_task(self.db, self.task)["stage"], "READY_FOR_MERGE")

    def test_audit_is_append_only(self):
        with sqlite3.connect(self.db) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE audit SET action='tampered' WHERE task_id=?", (self.task,))


    def test_chief_can_correct_implementation_sha_with_append_only_audit(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_APPROVE_IMPLEMENTATION"):
            transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "a" * 40, "approval_ref": "commit:implementation-approval"})
        with self.role_event("executor", "IMI_CMD: FACTORY_TASK_EXECUTE"):
            transition_task(self.db, self.task, "INDEPENDENT_REVIEW", "executor", "Bounded Factory Executor", {"implementation_sha": "b" * 40})
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_REBIND_IMPLEMENTATION"):
            version = rebind_implementation_sha(
                self.db, self.task, "b" * 40, "c" * 40,
                "Corrected duplicate patch application; exact single-application tree independently reproduced.",
                "commit:chief-sha-correction",
                "Implement the IMI master specification with bounded executor, non-Qwen independent review, independent QA, and explicit Chief release approval. Qwen remains PAUSED and is not invoked or required.",
            )
        task = get_task(self.db, self.task)
        self.assertEqual(task["implementation_sha"], "c" * 40)
        self.assertEqual(task["stage"], "INDEPENDENT_REVIEW")
        self.assertIn("Qwen remains PAUSED", task["goal"])
        self.assertEqual(task["version"], version)
        self.assertEqual(task["evidence"]["implementation_sha_correction"]["previous_sha"], "b" * 40)
        self.assertEqual(audit_count(self.db, self.task), 6)

    def test_implementation_sha_correction_requires_chief_event(self):
        with self.assertRaises(FactoryError):
            rebind_implementation_sha(
                self.db, self.task, "b" * 40, "c" * 40,
                "unauthorized correction", "fake",
            )


    def test_chief_can_approve_next_work_package_only_after_exact_sha_qa(self):
        with self.role_event("project_manager", "IMI_CMD: FACTORY_TASK_SPECIFY"):
            transition_task(self.db, self.task, "SPECIFICATION", "project_manager", "Bounded Factory Orchestrator", {})
        with self.role_event("architect", "IMI_CMD: FACTORY_TASK_ARCHITECT"):
            transition_task(self.db, self.task, "ARCHITECTURE", "architect", "ChatGPT", {"architecture_sha": "a" * 40})
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_APPROVE_IMPLEMENTATION"):
            transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {"architecture_sha": "a" * 40, "approval_ref": "commit:implementation-approval"})
        with self.role_event("executor", "IMI_CMD: FACTORY_TASK_EXECUTE"):
            transition_task(self.db, self.task, "INDEPENDENT_REVIEW", "executor", "Bounded Factory Executor", {"implementation_sha": "b" * 40})
        with self.role_event("engineering_reviewer", "IMI_CMD: FACTORY_TASK_ENGINEERING_REVIEW"):
            transition_task(self.db, self.task, "TESTING", "engineering_reviewer", "Independent Engineering Reviewer", {"reviewed_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS"})
        with self.role_event("quality_assurance", "IMI_CMD: FACTORY_TASK_QA"):
            transition_task(self.db, self.task, "CHIEF_APPROVAL", "quality_assurance", "Independent QA", {"tested_sha": "b" * 40, "reviewed_sha": "b" * 40, "reviewer": "Independent Engineering Reviewer", "review_status": "PASS", "qa_status": "PASS", "test_run_url": "https://github.com/run/qa"})
        evidence = {
            "chief_decision": "APPROVE_NEXT_WORK_PACKAGE",
            "previous_qa_sha": "b" * 40,
            "work_package_id": "WP-01-DATA-QUALITY-GATE",
            "acceptance_criteria": ["adapter provenance is explicit", "stale and malformed quotes fail closed"],
            "approval_ref": "owner-instruction:continue-and-build",
            "reason": "Owner directed continuation of the approved IMI build program.",
        }
        with self.chief_push_event("IMI_CMD: FACTORY_CHIEF_APPROVE_NEXT_WORK_PACKAGE"):
            with self.assertRaises(FactoryError):
                transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", {**evidence, "previous_qa_sha": "c" * 40})
            version = transition_task(self.db, self.task, "IMPLEMENTATION", "chief", "Chief", evidence)
        task = get_task(self.db, self.task)
        self.assertEqual(task["stage"], "IMPLEMENTATION")
        self.assertEqual(task["version"], version)
        self.assertEqual(task["evidence"]["work_package_id"], "WP-01-DATA-QUALITY-GATE")
        self.assertEqual(audit_count(self.db, self.task), 8)


if __name__ == "__main__":
    unittest.main()
