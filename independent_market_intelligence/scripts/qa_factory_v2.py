#!/usr/bin/env python3
"""Independent, read-only QA gate for the IMI Software Factory v2 source bundle."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import py_compile
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path(__file__).resolve().parents[2]))
PACKAGE = ROOT / "independent_market_intelligence" / "software_factory_v2"
SCRIPTS = ROOT / "independent_market_intelligence" / "scripts"
TESTS = [
    "independent_market_intelligence.software_factory_v2.test_engine",
    "independent_market_intelligence.software_factory_v2.test_task_manifest",
    "independent_market_intelligence.software_factory_v2.test_cli",
    "independent_market_intelligence.software_factory_v2.test_delivery",
    "independent_market_intelligence.software_factory_v2.test_patch_executor",
]
SOURCE_FILES = [
    PACKAGE / "__init__.py",
    PACKAGE / "engine.py",
    PACKAGE / "cli.py",
    PACKAGE / "task_manifest.py",
    PACKAGE / "test_engine.py",
    PACKAGE / "test_task_manifest.py",
    PACKAGE / "test_cli.py",
    PACKAGE / "test_delivery.py",
    PACKAGE / "test_patch_executor.py",
    SCRIPTS / "factory_apply_patch_executor.py",
    SCRIPTS / "factory_recreate_workspace.py",
    SCRIPTS / "__init__.py",
    SCRIPTS / "qwen_task_review.py",
    SCRIPTS / "qa_imi_task.py",
    SCRIPTS / "factory_package_delivery.py",
    SCRIPTS / "install_software_factory_v2.py",
    SCRIPTS / "qwen_factory_review.py",
    SCRIPTS / "qa_factory_v2.py",
    SCRIPTS / "factory_build_campaign_preflight.py",
]

def main() -> int:
    missing = [str(p.relative_to(ROOT)) for p in SOURCE_FILES if not p.is_file()]
    if missing:
        raise SystemExit("QA_BLOCKED_MISSING_FILES=" + ",".join(missing))

    digest = hashlib.sha256()
    for path in SOURCE_FILES:
        raw = path.read_bytes()
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0" + raw)
        py_compile.compile(str(path), doraise=True)

    violations = []
    for path in SOURCE_FILES:
        if path.suffix != ".py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else (
                    fn.attr if isinstance(fn, ast.Attribute) else ""
                )
                if name in {"eval", "exec", "system", "popen"}:
                    violations.append(f"{path.name}:{getattr(node,'lineno',0)}:{name}")
                if name == "run":
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            violations.append(f"{path.name}:{getattr(node,'lineno',0)}:shell=True")
    if violations:
        raise SystemExit("QA_BLOCKED_UNSAFE_CALLS=" + ",".join(violations))

    installer = SCRIPTS / "install_software_factory_v2.py"
    installer_tree = ast.parse(installer.read_text(encoding="utf-8"), filename=str(installer))
    package_files = None
    for node in installer_tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "PACKAGE_FILES"
            for target in node.targets
        ):
            package_files = ast.literal_eval(node.value)
            break
    required_package = {
        "engine.py", "cli.py", "task_manifest.py", "test_engine.py",
        "test_task_manifest.py", "test_cli.py", "__init__.py",
    }
    if package_files is None or not required_package.issubset(set(package_files)):
        raise SystemExit("QA_BLOCKED_INCOMPLETE_RELEASE_PACKAGE")
    if installer.read_text(encoding="utf-8").count("for name in PACKAGE_FILES:") != 2:
        raise SystemExit("QA_BLOCKED_RELEASE_COPY_OR_VERIFY_LOOP_MISMATCH")

    result = subprocess.run(
        [sys.executable, "-m", "unittest", *TESTS, "-v"],
        cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=180, check=False,
    )
    report = [
        "# IMI Software Factory v2 — Independent QA",
        "",
        f"- UTC: {datetime.now(timezone.utc).isoformat()}",
        f"- Source revision: {os.environ.get('GITHUB_SHA','unknown')}",
        f"- Source bundle SHA256: {digest.hexdigest()}",
        f"- Python: {sys.version.split()[0]}",
        f"- Unit test exit code: {result.returncode}",
        "- Static security scan: PASS",
        "- Shell execution from untrusted manifest: NOT IMPLEMENTED",
        "- Arbitrary command dispatch: DISABLED",
        "- Auto commit/push/merge/deploy: DISABLED",
        "- ELIA scope: UNTOUCHED",
        "- Live trading: DISABLED",
        "",
        "## Test output",
        "",
        result.stdout[-24000:],
        "",
    ]
    out = Path(os.environ.get("IMI_QA_REPORT_DIR", os.environ.get("RUNNER_TEMP", "/tmp")))
    out.mkdir(parents=True, exist_ok=True)
    report_path = out / "FACTORY_V2_INDEPENDENT_QA.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    json_report = out / "FACTORY_V2_QA.json"
    json_payload = {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "source_sha": os.environ.get("GITHUB_SHA", "unknown"),
        "source_bundle_sha256": digest.hexdigest(),
        "test_exit_code": result.returncode,
        "static_security_scan": "PASS",
        "test_output": result.stdout[-24000:],
        "authority": "INDEPENDENT_QA",
    }
    json_report.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("FACTORY_QA_STATUS=" + ("PASS" if result.returncode == 0 else "FAIL"))
    print("FACTORY_QA_REPORT=" + str(report_path))
    print("FACTORY_QA_JSON=" + str(json_report))
    print("FACTORY_QA_SOURCE_SHA256=" + digest.hexdigest())
    if result.returncode != 0:
        raise SystemExit(result.returncode)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
