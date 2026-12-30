import json
import tempfile
import unittest
from pathlib import Path

from .engine import init_db, list_tasks
from .task_manifest import dispatch_manifest


class TaskManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "factory.db"
        init_db(self.db)
        self.manifest = self.root / "task.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        self.manifest.write_text(json.dumps(data), encoding="utf-8")

    def valid(self):
        return {
            "operation": "create_task",
            "request_id": "IMI-FACTORY-0001",
            "title": "Complete secure software factory",
            "goal": "Build bounded runner gateway, Qwen review, Popebot adapter and independent QA.",
            "scope": "IMI_ONLY",
        }

    def test_create_task_from_exact_manifest(self):
        self.write(self.valid())
        result = dispatch_manifest(self.db, self.manifest)
        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["task"]["stage"], "INTAKE")
        self.assertEqual(len(list_tasks(self.db)), 1)

    def test_idempotent_request(self):
        self.write(self.valid())
        first = dispatch_manifest(self.db, self.manifest)
        second = dispatch_manifest(self.db, self.manifest)
        self.assertEqual(first["task"]["id"], second["task"]["id"])
        self.assertEqual(len(list_tasks(self.db)), 1)

    def test_rejects_unknown_fields_and_non_imi_scope(self):
        data = self.valid()
        data["shell"] = "rm -rf /"
        self.write(data)
        with self.assertRaises(ValueError):
            dispatch_manifest(self.db, self.manifest)
        data = self.valid()
        data["scope"] = "ELIA"
        self.write(data)
        with self.assertRaises(ValueError):
            dispatch_manifest(self.db, self.manifest)

    def test_rejects_unsupported_operation(self):
        data = self.valid()
        data["operation"] = "execute_shell"
        self.write(data)
        with self.assertRaises(ValueError):
            dispatch_manifest(self.db, self.manifest)


if __name__ == "__main__":
    unittest.main()
