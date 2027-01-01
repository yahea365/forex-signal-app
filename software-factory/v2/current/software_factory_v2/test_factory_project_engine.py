from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from software_factory_v2.engine import (
    ROLE_NAMES,
    FactoryError,
    attach_worker_lease,
    create_task,
    get_task,
    init_db,
    list_worker_leases,
    recover_expired_worker_leases,
    transition_task,
)
from software_factory_v2.task_manifest import dispatch_manifest_data


class FactoryProjectEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "factory.db"
        init_db(self.db)
        self.context = {
            "source": "factory_bridge",
            "authorized": True,
            "chief_authorized": False,
            "user_id": "owner-1",
            "channel": "telegram",
            "chat_id": "private-chat-1",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def create_project_task(self, request_id="telegram-engine-001"):
        return create_task(
            self.db, "Demo application", "Build a secure inventory application",
            actor="Popebot Telegram Bridge", request_id=request_id,
            scope="FACTORY_PROJECT", project_id="demo-app",
            repo_full_name="yahea365/demo-app",
            created_by_user_id="owner-1", created_by_channel="telegram",
            created_by_chat_id="private-chat-1", return_created=True,
        )

    def test_project_worker_chain_requires_review_qa_and_explicit_chief_approval(self):
        task_id, created = self.create_project_task()
        self.assertTrue(created)
        version = transition_task(
            self.db, task_id, "SPECIFICATION", "project_manager",
            ROLE_NAMES["project_manager"], {}, expected_version=1,
            trusted_context=self.context,
        )
        impl_id = "11111111-1111-4111-8111-111111111111"
        attach_worker_lease(
            self.db, task_id, job_id=impl_id, job_role="implementation",
            branch=f"agent-job/{impl_id}", repo_full_name="yahea365/demo-app",
            expected_version=version, trusted_context=self.context,
        )
        task = get_task(self.db, task_id)
        self.assertEqual(task["agent_job_id"], impl_id)
        version = task["version"]

        implementation_sha = "a" * 40
        implementation_evidence = {
            "implementation_sha": implementation_sha,
            "implementation_pr_url": "https://github.com/yahea365/demo-app/pull/1",
        }
        version = transition_task(
            self.db, task_id, "INDEPENDENT_REVIEW", "executor",
            ROLE_NAMES["executor"], implementation_evidence,
            expected_version=version, trusted_context=self.context,
        )
        task = get_task(self.db, task_id)
        self.assertEqual(task["implementation_sha"], implementation_sha)
        self.assertEqual(task["executor"], ROLE_NAMES["executor"])

        audit_id = "22222222-2222-4222-8222-222222222222"
        attach_worker_lease(
            self.db, task_id, job_id=audit_id, job_role="audit",
            branch=f"agent-job/{audit_id}", repo_full_name="yahea365/demo-app",
            expected_version=version, trusted_context=self.context,
        )
        task = get_task(self.db, task_id)
        version = task["version"]
        review = {
            "reviewed_sha": implementation_sha,
            "reviewer": audit_id,
            "review_status": "PASS",
        }
        version = transition_task(
            self.db, task_id, "TESTING", "engineering_reviewer",
            ROLE_NAMES["engineering_reviewer"], review,
            expected_version=version, trusted_context=self.context,
        )
        qa = {
            **review,
            "tested_sha": implementation_sha,
            "qa_status": "PASS",
            "test_run_url": "https://github.com/yahea365/demo-app/actions/runs/123",
        }
        version = transition_task(
            self.db, task_id, "CHIEF_APPROVAL", "quality_assurance",
            ROLE_NAMES["quality_assurance"], qa,
            expected_version=version, trusted_context=self.context,
        )
        chief_context = {**self.context, "chief_authorized": True}
        final = {
            **qa,
            "chief_decision": "APPROVE",
            "approval_ref": "telegram-chief-approval-1",
        }
        transition_task(
            self.db, task_id, "READY_FOR_MERGE", "chief",
            ROLE_NAMES["chief"], final,
            expected_version=version, trusted_context=chief_context,
        )
        task = get_task(self.db, task_id)
        self.assertEqual(task["stage"], "READY_FOR_MERGE")
        leases = {item["job_role"]: item["status"] for item in list_worker_leases(self.db, task_id)}
        self.assertEqual(leases, {"implementation": "COMPLETED", "audit": "COMPLETED"})

    def test_factory_bridge_identity_is_bound_to_the_task_owner(self):
        task_id, _ = self.create_project_task()
        wrong = {**self.context, "user_id": "other-user"}
        with self.assertRaises(FactoryError):
            transition_task(
                self.db, task_id, "SPECIFICATION", "project_manager",
                ROLE_NAMES["project_manager"], {}, expected_version=1,
                trusted_context=wrong,
            )

    def test_imi_only_tasks_do_not_accept_telegram_bridge_authority(self):
        task_id = create_task(
            self.db, "IMI task", "Existing IMI-only workflow",
            request_id="imi-engine-0001", scope="IMI_ONLY",
        )
        with self.assertRaises(FactoryError):
            transition_task(
                self.db, task_id, "SPECIFICATION", "project_manager",
                ROLE_NAMES["project_manager"], {}, expected_version=1,
                trusted_context=self.context,
            )

    def test_expired_worker_lease_blocks_task_and_recovery_is_idempotent(self):
        task_id, _ = self.create_project_task("telegram-engine-lease")
        version = transition_task(
            self.db, task_id, "SPECIFICATION", "project_manager",
            ROLE_NAMES["project_manager"], {}, expected_version=1,
            trusted_context=self.context,
        )
        job_id = "33333333-3333-4333-8333-333333333333"
        attach_worker_lease(
            self.db, task_id, job_id=job_id, job_role="implementation",
            branch=f"agent-job/{job_id}", repo_full_name="yahea365/demo-app",
            expected_version=version, trusted_context=self.context, lease_seconds=1,
        )
        future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(timespec="seconds")
        recovered = recover_expired_worker_leases(self.db, now=future)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["task_id"], task_id)
        self.assertEqual(get_task(self.db, task_id)["stage"], "BLOCKED")
        self.assertEqual(list_worker_leases(self.db, task_id)[0]["status"], "EXPIRED")
        self.assertEqual(recover_expired_worker_leases(self.db, now=future), [])

    def test_request_id_is_idempotent_but_payload_conflicts_are_rejected(self):
        first, created = self.create_project_task("telegram-engine-idem")
        again, created_again = self.create_project_task("telegram-engine-idem")
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first, again)
        with self.assertRaises(FactoryError):
            create_task(
                self.db, "Different title", "Different goal",
                request_id="telegram-engine-idem", scope="FACTORY_PROJECT",
                project_id="different-app", repo_full_name="yahea365/different-app",
            )

    def test_multi_project_manifest_is_validated_and_dispatched(self):
        result = dispatch_manifest_data(self.db, {
            "operation": "create_task",
            "request_id": "telegram-manifest-01",
            "title": "Manifest project",
            "goal": "Create a project from a validated manifest",
            "scope": "FACTORY_PROJECT",
            "project_id": "manifest-app",
            "repo_full_name": "yahea365/manifest-app",
        }, user_id="owner-1", channel="telegram", chat_id="private-chat-1")
        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["task"]["scope"], "FACTORY_PROJECT")
        self.assertEqual(result["task"]["project_id"], "manifest-app")
        with self.assertRaises(ValueError):
            dispatch_manifest_data(self.db, {
                "operation": "create_task",
                "request_id": "telegram-manifest-02",
                "title": "Bad scope",
                "goal": "Must be rejected",
                "scope": "OTHER",
                "project_id": "other",
            })


if __name__ == "__main__":
    unittest.main()
