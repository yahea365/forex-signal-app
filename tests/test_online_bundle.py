import tempfile
import unittest
from pathlib import Path

from scripts.prepare_online_android_assets import prepare


class OnlineBundleTests(unittest.TestCase):
    def test_https_origin_is_embedded_in_android_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            static = root / "app" / "static"
            static.mkdir(parents=True)
            (static / "index.html").write_text("<html></html>", encoding="utf-8")
            (static / "api-base.js").write_text("/* api */", encoding="utf-8")
            (static / "runtime-config.js").write_text("old", encoding="utf-8")
            result = prepare("https://elia.example.com", root=root)
            self.assertTrue(result["ok"])
            runtime = root / "android-offline-shell/app/src/main/assets/www/static/runtime-config.js"
            generated = runtime.read_text(encoding="utf-8")
            self.assertIn('"apiBaseUrl":"https://elia.example.com"', generated)
            self.assertIn("*/\n(function(root)", generated)
            self.assertNotIn("*/\\n(function(root)", generated)

    def test_rejects_non_https_or_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                prepare("http://elia.example.com", root=Path(tmp))
            with self.assertRaises(SystemExit):
                prepare("https://elia.example.com/api", root=Path(tmp))


if __name__ == "__main__":
    unittest.main()
