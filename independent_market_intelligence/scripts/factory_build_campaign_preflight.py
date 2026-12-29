#!/usr/bin/env python3
"""Fail-closed preflight for the one-command IMI build campaign; never executes code."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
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
    if popebot.get("hardcoded_main_base") is True:
        blockers.append("POPEBOT_WORKER_BASE_BRANCH_HARD_CODED_TO_MAIN")
    if popebot.get("auto_merge_default_true") is True:
        blockers.append("POPEBOT_AUTO_MERGE_DEFAULT_ENABLED")

    claude_path = shutil.which("claude")
    redqueen_path = shutil.which("redqueen")
    rootless_socket = Path("/run/user/1000/docker.sock").is_socket()
    verified_worker = os.environ.get("IMI_VERIFIED_CODE_WORKER") == "CLAUDE_CODE_RESTRICTED_AUTHENTICATED"
    if not verified_worker:
        blockers.append("NO_VERIFIED_BOUNDED_CODE_WRITING_WORKER")
    if not rootless_socket:
        blockers.append("ROOTLESS_DOCKER_ISOLATION_UNAVAILABLE")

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
            "verified_bounded_worker": verified_worker,
        },
        "blockers": blockers,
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
