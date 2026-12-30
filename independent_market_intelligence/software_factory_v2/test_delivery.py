from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "independent_market_intelligence" / "scripts" / "factory_package_delivery.py"
SPEC = importlib.util.spec_from_file_location("factory_package_delivery", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class FactoryDeliveryPolicyTests(unittest.TestCase):
    def test_imi_android_source_and_build_docs_are_included(self):
        self.assertTrue(MODULE.safe_member("independent_market_intelligence/app/main.py"))
        self.assertTrue(MODULE.safe_member("docs/imi-build/IMI_MASTER_BUILD_SPEC.md"))
        self.assertTrue(MODULE.safe_member("imi-android/app/src/main/assets/index.html"))
        self.assertFalse(MODULE.safe_member("ELIA_QUANT/src/main.py"))
        self.assertFalse(MODULE.safe_member("other_project/private.py"))

    def test_secrets_and_runtime_data_are_excluded(self):
        for path in (
            ".env", ".env.production", "independent_market_intelligence/.env",
            "independent_market_intelligence/data/cache.sqlite",
            "independent_market_intelligence/config/private.pem",
            "independent_market_intelligence/keys/id_rsa",
            "independent_market_intelligence/.git/config",
        ):
            self.assertFalse(MODULE.safe_member(path), path)

    def test_path_traversal_is_excluded(self):
        self.assertFalse(MODULE.safe_member("../ELIA_QUANT/secret.txt"))
        self.assertFalse(MODULE.safe_member("docs/imi-build/../../outside.txt"))

    def test_packager_requires_exact_sha_and_emits_imi_only_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "workspace"
            (workspace / "independent_market_intelligence" / "app").mkdir(parents=True)
            (workspace / "docs" / "imi-build").mkdir(parents=True)
            android = workspace / "imi-android" / "app" / "src" / "main" / "assets"
            android.mkdir(parents=True)
            (workspace / "ELIA_QUANT").mkdir()
            (workspace / "independent_market_intelligence" / "app" / "main.py").write_text("print('IMI')\n")
            (workspace / "docs" / "imi-build" / "spec.md").write_text("# IMI\n")
            (android / "index.html").write_text("<html>IMI</html>")
            (workspace / "ELIA_QUANT" / "secret.txt").write_text("must not ship")
            (workspace / ".env").write_text("SECRET=hidden")
            (workspace / "independent_market_intelligence" / "app" / "cache.sqlite").write_bytes(b"db")
            source_sha = "a" * 40
            review = root / "review.json"
            qa = root / "qa.json"
            review.write_text(json.dumps({
                "status": "PASS", "source_sha": source_sha,
                "review_type": "DETERMINISTIC_INDEPENDENT_ENGINEERING_REVIEW",
                "reviewer": "Independent Engineering Reviewer",
                "test_gaps": [], "findings": [],
            }))
            qa.write_text(json.dumps({
                "status": "PASS", "source_sha": source_sha, "test_exit_code": 0,
                "static_security_scan": "PASS", "bandit_exit_code": 0,
                "dependency_audit_exit_code": 0, "authority": "INDEPENDENT_QA",
            }))
            output = root / "delivery.zip"
            argv = [
                "factory_package_delivery.py", "--workspace", str(workspace),
                "--output", str(output), "--source-sha", source_sha,
                "--review-report", str(review), "--qa-report", str(qa),
            ]
            stdout = io.StringIO()
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(stdout):
                self.assertEqual(MODULE.main(), 0)
            self.assertTrue(output.is_file())
            with zipfile.ZipFile(output) as archive:
                names = set(archive.namelist())
            self.assertIn("independent_market_intelligence/app/main.py", names)
            self.assertIn("docs/imi-build/spec.md", names)
            self.assertIn("imi-android/app/src/main/assets/index.html", names)
            self.assertIn("DELIVERY_MANIFEST.json", names)
            self.assertIn("evidence/INDEPENDENT_ENGINEERING_REVIEW.json", names)
            self.assertNotIn("ELIA_QUANT/secret.txt", names)
            self.assertNotIn(".env", names)
            self.assertNotIn("independent_market_intelligence/app/cache.sqlite", names)

    def test_packager_blocks_sha_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = root / "workspace"
            (workspace / "independent_market_intelligence").mkdir(parents=True)
            (workspace / "docs" / "imi-build").mkdir(parents=True)
            (workspace / "imi-android" / "app" / "src" / "main" / "assets").mkdir(parents=True)
            (workspace / "independent_market_intelligence" / "main.py").write_text("pass\n")
            (workspace / "docs" / "imi-build" / "spec.md").write_text("# IMI\n")
            (workspace / "imi-android" / "app" / "src" / "main" / "assets" / "index.html").write_text("<html>IMI</html>")
            review = root / "review.json"
            qa = root / "qa.json"
            review.write_text(json.dumps({
                "status": "PASS", "source_sha": "b" * 40,
                "review_type": "DETERMINISTIC_INDEPENDENT_ENGINEERING_REVIEW",
                "reviewer": "Independent Engineering Reviewer", "test_gaps": [],
            }))
            qa.write_text(json.dumps({
                "status": "PASS", "source_sha": "a" * 40, "test_exit_code": 0,
                "static_security_scan": "PASS", "bandit_exit_code": 0,
                "dependency_audit_exit_code": 0, "authority": "INDEPENDENT_QA",
            }))
            argv = [
                "factory_package_delivery.py", "--workspace", str(workspace),
                "--output", str(root / "delivery.zip"), "--source-sha", "a" * 40,
                "--review-report", str(review), "--qa-report", str(qa),
            ]
            with patch.object(sys, "argv", argv), self.assertRaises(SystemExit):
                MODULE.main()


if __name__ == "__main__":
    unittest.main()
