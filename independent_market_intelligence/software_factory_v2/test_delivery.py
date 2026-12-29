from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "independent_market_intelligence" / "scripts" / "factory_package_delivery.py"
SPEC = importlib.util.spec_from_file_location("factory_package_delivery", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class FactoryDeliveryPolicyTests(unittest.TestCase):
    def test_only_imi_and_build_docs_are_included(self):
        self.assertTrue(MODULE.safe_member("independent_market_intelligence/app/main.py"))
        self.assertTrue(MODULE.safe_member("docs/imi-build/IMI_MASTER_BUILD_SPEC.md"))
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


if __name__ == "__main__":
    unittest.main()
