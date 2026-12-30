from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "independent_market_intelligence" / "scripts" / "factory_apply_patch_executor.py"
SPEC = importlib.util.spec_from_file_location("factory_apply_patch_executor", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

RECREATE_SCRIPT = REPO_ROOT / "independent_market_intelligence" / "scripts" / "factory_recreate_workspace.py"
RECREATE_SPEC = importlib.util.spec_from_file_location("factory_recreate_workspace", RECREATE_SCRIPT)
RECREATE = importlib.util.module_from_spec(RECREATE_SPEC)
assert RECREATE_SPEC and RECREATE_SPEC.loader
RECREATE_SPEC.loader.exec_module(RECREATE)


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True,
    ).stdout.strip()


class FactoryPatchExecutorTests(unittest.TestCase):
    def make_workspace(self, root: Path) -> tuple[Path, str, Path]:
        workspace = root / "workspace"
        (workspace / "independent_market_intelligence" / "app").mkdir(parents=True)
        (workspace / "docs" / "imi-build").mkdir(parents=True)
        android_assets = workspace / "imi-android" / "app" / "src" / "main" / "assets"
        android_assets.mkdir(parents=True)
        (workspace / ".imi-commands" / "patches").mkdir(parents=True)
        source = workspace / "independent_market_intelligence" / "app" / "main.py"
        source.write_text("print('before')\n", encoding="utf-8")
        (workspace / "docs" / "imi-build" / "spec.md").write_text("# IMI\n", encoding="utf-8")
        (android_assets / "index.html").write_text("<html>IMI</html>", encoding="utf-8")
        (workspace / "ELIA_QUANT").mkdir()
        (workspace / "ELIA_QUANT" / "private.txt").write_text("must not be checked out")
        git(workspace, "init", "-q")
        git(workspace, "config", "user.name", "Factory Test")
        git(workspace, "config", "user.email", "factory-test@example.invalid")
        git(workspace, "add", "--all")
        git(workspace, "commit", "-m", "baseline")
        base_sha = git(workspace, "rev-parse", "HEAD")
        return workspace, base_sha, source

    def write_manifest(self, workspace: Path, base_sha: str, patch: bytes) -> Path:
        patch_rel = ".imi-commands/patches/wp00.patch"
        (workspace / patch_rel).write_bytes(patch)
        manifest = {
            "operation": "apply_approved_patch",
            "task_id": MODULE.TASK_ID,
            "request_id": MODULE.REQUEST_ID,
            "scope": "IMI_ONLY",
            "base_sha": base_sha,
            "patches": [{"path": patch_rel, "sha256": hashlib.sha256(patch).hexdigest()}],
        }
        path = workspace / ".imi-commands" / "build-manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        return path

    def test_hash_pinned_patch_applies_without_commit_or_push(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace, base_sha, source = self.make_workspace(root)
            patch = (
                "diff --git a/independent_market_intelligence/app/main.py b/independent_market_intelligence/app/main.py\n"
                "--- a/independent_market_intelligence/app/main.py\n"
                "+++ b/independent_market_intelligence/app/main.py\n"
                "@@ -1 +1 @@\n"
                "-print('before')\n"
                "+print('after')\n"
            ).encode()
            manifest = self.write_manifest(workspace, base_sha, patch)
            output = root / "receipt.json"
            receipt = MODULE.apply_bundle(workspace, manifest, output)
            self.assertEqual(receipt["status"], "PATCH_APPLIED_IN_DISPOSABLE_WORKSPACE")
            self.assertEqual(receipt["base_sha"], base_sha)
            self.assertRegex(receipt["implementation_sha"], r"^[0-9a-f]{40}$")
            self.assertEqual(git(workspace, "rev-parse", "HEAD"), base_sha)
            self.assertEqual(source.read_text(encoding="utf-8"), "print('after')\n")
            self.assertEqual(git(workspace, "diff", "--cached", "--name-status"), "M\tindependent_market_intelligence/app/main.py")
            self.assertFalse(receipt["execution"]["git_commit_created"])
            self.assertFalse(receipt["execution"]["git_push"])

    def test_hash_pinned_patch_adds_new_allowlisted_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace, base_sha, _ = self.make_workspace(root)
            patch = (
                "diff --git a/docs/imi-build/new-report.md b/docs/imi-build/new-report.md\n"
                "new file mode 100644\n"
                "--- /dev/null\n"
                "+++ b/docs/imi-build/new-report.md\n"
                "@@ -0,0 +1 @@\n"
                "+# New report\n"
            ).encode()
            manifest = self.write_manifest(workspace, base_sha, patch)
            receipt = MODULE.apply_bundle(workspace, manifest, root / "receipt.json")
            target = workspace / "docs/imi-build/new-report.md"
            self.assertEqual(target.read_text(encoding="utf-8"), "# New report\n")
            self.assertEqual(receipt["changed_files"], [{"status": "A", "path": "docs/imi-build/new-report.md"}])
            self.assertEqual(git(workspace, "diff", "--cached", "--name-status"), "A\tdocs/imi-build/new-report.md")

    def test_manifest_rejects_elia_or_path_traversal_targets(self):
        for target in (
            "ELIA_QUANT/private.py", "../ELIA_QUANT/private.py", "/tmp/escape.py",
            "independent_market_intelligence/.env", "independent_market_intelligence/.env.production",
            "independent_market_intelligence/secrets/token.json",
            "independent_market_intelligence/config/private.pem",
            "independent_market_intelligence/keys/id_rsa",
        ):
            with self.subTest(target=target):
                with self.assertRaises(MODULE.ExecutorError):
                    MODULE.validate_target_path(target)

    def test_android_client_path_is_inside_imi_allowlist(self):
        self.assertEqual(
            MODULE.validate_target_path("imi-android/app/src/main/assets/index.html"),
            "imi-android/app/src/main/assets/index.html",
        )

    def test_patch_rejects_symbolic_link_mode(self):
        patch = (
            "diff --git a/independent_market_intelligence/app/link b/independent_market_intelligence/app/link\n"
            "new file mode 120000\n"
            "--- /dev/null\n"
            "+++ b/independent_market_intelligence/app/link\n"
            "@@ -0,0 +1 @@\n"
            "+/etc/passwd\n"
        )
        with self.assertRaises(MODULE.ExecutorError):
            MODULE.parse_patch_targets(patch)

    def test_recreate_helper_rebuilds_same_tree_from_base_and_pinned_patch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, base_sha, source_file = self.make_workspace(root)
            patch = (
                "diff --git a/independent_market_intelligence/app/main.py b/independent_market_intelligence/app/main.py\n"
                "--- a/independent_market_intelligence/app/main.py\n"
                "+++ b/independent_market_intelligence/app/main.py\n"
                "@@ -1 +1 @@\n"
                "-print('before')\n"
                "+print('after')\n"
            ).encode()
            manifest = self.write_manifest(source, base_sha, patch)
            git(source, "add", "--all")
            git(source, "commit", "-m", "add hash-pinned build manifest")
            workspace = root / "recreated"
            receipt_path = root / "recreated-receipt.json"
            receipt = RECREATE.recreate(source, manifest, workspace, receipt_path)
            self.assertEqual(receipt["base_sha"], base_sha)
            self.assertEqual(source_file.read_text(encoding="utf-8"), "print('before')\n")
            self.assertEqual((workspace / "independent_market_intelligence/app/main.py").read_text(encoding="utf-8"), "print('after')\n")
            self.assertFalse((workspace / "ELIA_QUANT").exists())\n            self.assertTrue((workspace / "imi-android/app/src/main/assets/index.html").is_file())
            self.assertEqual(git(workspace, "rev-parse", "HEAD"), base_sha)
            self.assertTrue(receipt_path.is_file())

    def test_manifest_rejects_patch_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace, base_sha, _ = self.make_workspace(root)
            manifest = self.write_manifest(
                workspace, base_sha,
                b"diff --git a/independent_market_intelligence/app/main.py b/independent_market_intelligence/app/main.py\n",
            )
            data = json.loads(manifest.read_text())
            data["patches"][0]["sha256"] = "0" * 64
            manifest.write_text(json.dumps(data))
            with self.assertRaises(MODULE.ExecutorError):
                MODULE.apply_bundle(workspace, manifest, root / "receipt.json")


if __name__ == "__main__":
    unittest.main()
