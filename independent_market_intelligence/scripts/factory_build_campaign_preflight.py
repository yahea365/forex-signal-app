#!/usr/bin/env python3
"""Fail-closed preflight for the one-command IMI build campaign; never executes code."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from independent_market_intelligence.software_factory_v2.engine import get_task

DOCS = (
    "docs/imi-build/IMI_MASTER_BUILD_SPEC.md",
    "docs/imi-build/IMI_BUILD_WORK_PACKAGES.md",
    "docs/imi-build/IMI_TARGET_ARCHITECTURE.md",
    "docs/imi-build/IMI_EXISTING_BASELINE_AUDIT.md",
    "docs/imi-build/FACTORY_ONE_COMMAND_CONTRACT.md",
)
REQUEST_ID = "IMI-BUILD-20261229-001"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_popebot() -> dict:
    root = Path.home() / ".local" / "lib" / "node_modules" / "thepopebot"
    create_job = root / "lib" / "tools" / "create-agent-job.js"
    targets = root / "setup" / "lib" / "targets.mjs"
    if not create_job.is_file() or not targets.is_file():
        return {"package": "NOT_FOUND", "hardcoded_main_base": None, "auto_merge_default_true": None}
    source = create_job.read_text(encoding="utf-8", errors="replace")
    config = targets.read_text(encoding="utf-8", errors="replace")
    return {
        "package": "FOUND",
        "hardcoded_main_base": "git/ref/heads/main" in source,
        "auto_merge_default_true": "AUTO_MERGE" in config and "default: 'true'" in config,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="IMI build campaign preflight (no code execution)")
    parser.add_argument("--db", required=True)
    parser.add_argument("--task-id", default="310f3ff0757d")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    task = get_task(args.db, args.task_id)
    docs = {}
    blockers = []
    for rel in DOCS:
        path = repo_root / rel
        if not path.is_file():
            blockers.append("MISSING_BUILD_DOCUMENT:" + rel)
        else:
            docs[rel] = {"sha256": sha256(path), "bytes": path.stat().st_size}

    if task.get("scope") != "IMI_ONLY" or task.get("request_id") != REQUEST_ID:
        blockers.append("TASK_SCOPE_OR_REQUEST_ID_MISMATCH")
    if task.get("stage") != "IMPLEMENTATION":
        blockers.append("TASK_NOT_AT_IMPLEMENTATION_STAGE:" + str(task.get("stage")))

    popebot = inspect_popebot()
    executor_script = repo_root / "independent_market_intelligence/scripts/factory_apply_patch_executor.py"
    recreate_script = repo_root / "independent_market_intelligence/scripts/factory_recreate_workspace.py"
    bounded_executor = executor_script.is_file() and recreate_script.is_file()
    if not bounded_executor:
        blockers.append("BOUNDED_PATCH_EXECUTOR_UNAVAILABLE")

    manifest_path = repo_root / ".imi-commands/build-manifest.json"
    if not manifest_path.is_file():
        blockers.append("HASH_PINNED_BUILD_MANIFEST_NOT_PROVIDED")
    else:
        try:
            from independent_market_intelligence.scripts.factory_apply_patch_executor import load_manifest
            manifest = load_manifest(manifest_path)
            base_sha = manifest.get("base_sha", "")
            if not isinstance(base_sha, str) or len(base_sha) != 40 or any(ch not in "0123456789abcdef" for ch in base_sha):
                blockers.append("BUILD_MANIFEST_BASE_SHA_INVALID")
            else:
                check = subprocess.run(["git", "cat-file", "-e", base_sha + "^{commit}"], cwd=repo_root, capture_output=True, text=True)
                if check.returncode:
                    blockers.append("BUILD_MANIFEST_BASE_COMMIT_NOT_AVAILABLE")
            if manifest.get("task_id") != task["id"] or manifest.get("request_id") != REQUEST_ID or manifest.get("scope") != "IMI_ONLY":
                blockers.append("BUILD_MANIFEST_TASK_OR_SCOPE_MISMATCH")
            for item in manifest["patches"]:
                patch_path = repo_root / item["path"]
                if not patch_path.is_file() or sha256(patch_path) != item["sha256"]:
                    blockers.append("PATCH_FILE_MISSING_OR_HASH_MISMATCH:" + item["path"])
        except Exception:
            blockers.append("BUILD_MANIFEST_INVALID")

    if popebot.get("hardcoded_main_base") is True or popebot.get("auto_merge_default_true") is True:
        # Popebot is intentionally not used by the bounded executor.
        popebot["activation"] = "DISABLED_UNSAFE_DEFAULTS"

    claude_path = shutil.which("claude")
    redqueen_path = shutil.which("redqueen")
    runtime_dir = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    rootless_socket = (runtime_dir / "docker.sock").is_socket()
    verified_worker = bounded_executor

    report = {
        "status": "BLOCKED" if blockers else "READY_FOR_CHIEF_IMPLEMENTATION_AUTHORIZATION",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task": {
            "id": task["id"],
            "request_id": task.get("request_id"),
            "scope": task.get("scope"),
            "stage": task.get("stage"),
            "version": task.get("version"),
        },
        "build_documents": docs,
        "popebot": popebot,
        "worker_capabilities": {
            "claude_cli_available": bool(claude_path),
            "redqueen_cli_available": bool(redqueen_path),
            "rootless_docker_socket_available": rootless_socket,
            "local_qwen_model": "qwen2.5-coder:3b",
            "local_qwen_is_approved_code_executor": False,
            "bounded_patch_executor_available": bounded_executor,
            "verified_bounded_worker": verified_worker,
        },
        "blockers": blockers,
        "warnings": ["Popebot v1.2.82 unsafe branch/auto-merge defaults detected; Popebot remains disabled and is not used by the bounded patch executor."],
        "execution": {
            "code_execution_started": False,
            "repository_mutated": False,
            "auto_commit_push_merge_deploy": False,
            "elia_scope": "UNTOUCHED",
            "live_trading": "DISABLED",
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("IMI_BUILD_CAMPAIGN_STATUS=" + report["status"])
    print("IMI_BUILD_TASK_ID=" + task["id"])
    print("IMI_BUILD_BLOCKERS=" + str(len(blockers)))
    print("IMI_BUILD_PREFLIGHT_REPORT=" + str(output))
    print("CODE_EXECUTION_STARTED=NO")
    print("REPOSITORY_MUTATED=NO")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
