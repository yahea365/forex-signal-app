#!/usr/bin/env python3
"""Independent full IMI test and dependency gate for an exact implementation tree."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def run(command: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    output = (result.stdout or "") + (result.stderr or "")
    return result.returncode, output[-30000:]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run independent IMI task QA on exact tree SHA")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    workspace = Path(args.workspace).resolve()
    app = workspace / "independent_market_intelligence"
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    tree_sha = str(receipt.get("implementation_sha", ""))
    if receipt.get("status") != "PATCH_APPLIED_IN_DISPOSABLE_WORKSPACE" or receipt.get("scope") != "IMI_ONLY" or len(tree_sha) != 40:
        raise SystemExit("invalid implementation receipt")
    actual_tree = subprocess.run(["git", "write-tree"], cwd=workspace, check=True, capture_output=True, text=True, timeout=30).stdout.strip()
    if actual_tree != tree_sha:
        raise SystemExit("QA workspace tree SHA differs from executor receipt")
    if not (app / "requirements.txt").is_file() or not (app / "tests").is_dir():
        raise SystemExit("IMI requirements or tests directory missing")

    compile_code, compile_output = run(["python", "-m", "compileall", "-q", "app", "tests"], app, 180)
    test_code, test_output = run(["python", "-m", "pytest", "-q", "tests", "--tb=short", "-rA", "--junitxml=test-results.xml"], app, 1200)
    bandit_code, bandit_output = run(["bandit", "-q", "-r", "app", "-lll"], app, 600)
    audit_code, audit_output = run(["pip-audit", "-r", "requirements.txt", "-r", "requirements-runtime.txt"], app, 600)

    status = "PASS" if compile_code == 0 and test_code == 0 and bandit_code == 0 and audit_code == 0 else "FAIL"
    combined = (
        "=== COMPILE ===\n" + compile_output
        + "\n=== PYTEST ===\n" + test_output
        + "\n=== DEPENDENCY AUDIT ===\n" + audit_output
    )
    report = {
        "status": status,
        "source_sha": tree_sha,
        "source_sha_kind": "git_tree_object",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "compile_exit_code": compile_code,
        "test_exit_code": test_code,
        "bandit_exit_code": bandit_code,
        "dependency_audit_exit_code": audit_code,
        "static_security_scan": "PASS" if bandit_code == 0 else "FAIL",
        "test_run_url": (
            os.environ.get("GITHUB_SERVER_URL", "https://github.com") + "/"
            + os.environ.get("GITHUB_REPOSITORY", "yahea365/forex-signal-app")
            + "/actions/runs/" + os.environ.get("GITHUB_RUN_ID", "unknown")
        ),
        "authority": "INDEPENDENT_QA",
        "live_trading": "DISABLED",
        "auto_commit_push_merge_deploy": "DISABLED",
        "output": combined[-30000:],
    }
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "IMI_TASK_QA.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "IMI_TASK_QA.txt").write_text(combined, encoding="utf-8")
    print("IMI_TASK_QA_STATUS=" + status)
    print("IMI_TASK_QA_SOURCE_SHA=" + tree_sha)
    print("IMI_TASK_QA_JSON=" + str(json_path))
    print("IMI_TASK_QA_COMPILE_EXIT=" + str(compile_code))
    print("IMI_TASK_QA_TEST_EXIT=" + str(test_code))
    print("IMI_TASK_QA_BANDIT_EXIT=" + str(bandit_code))
    print("IMI_TASK_QA_DEPENDENCY_AUDIT_EXIT=" + str(audit_code))
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
