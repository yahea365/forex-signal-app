import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from .cli import main


class FactoryCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "factory.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_and_list_task(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["--db", str(self.db), "new", "--title", "CLI task", "--goal", "Test safe CLI"])
        created = json.loads(output.getvalue())
        self.assertEqual(created["stage"], "INTAKE")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["--db", str(self.db), "list"])
        self.assertEqual(len(json.loads(output.getvalue())), 1)

    def test_show_request_resolves_stable_task_identity(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main([
                "--db", str(self.db), "new", "--title", "Request task",
                "--goal", "Resolve from request ID", "--request-id", "IMI-CLI-REQUEST-01",
            ])
        created = json.loads(output.getvalue())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["--db", str(self.db), "show-request", "--request-id", "IMI-CLI-REQUEST-01"])
        shown = json.loads(output.getvalue())
        self.assertEqual(shown["id"], created["id"])
        self.assertEqual(shown["request_id"], "IMI-CLI-REQUEST-01")

    def test_cli_rejects_caller_selected_role_and_actor(self):
        with self.assertRaises(SystemExit):
            main([
                "--db", str(self.db), "transition", "--id", "task12345678",
                "--to", "IMPLEMENTATION", "--role", "chief", "--actor", "Chief",
            ])

    def test_transition_requires_trusted_runner_actor(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["--db", str(self.db), "new", "--title", "Task", "--goal", "Goal"])
        task_id = json.loads(output.getvalue())["id"]
        with self.assertRaises(SystemExit):
            main(["--db", str(self.db), "transition", "--id", task_id, "--to", "SPECIFICATION"])


if __name__ == "__main__":
    unittest.main()
