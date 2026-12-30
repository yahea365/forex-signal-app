#!/usr/bin/env python3
"""Apply a bounded, hash-pinned IMI patch bundle in a disposable Git workspace."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ALLOWED_PREFIXES = ("independent_market_intelligence/", "imi-android/", "docs/imi-build/")
PATCH_ROOT = ".imi-commands/patches"
REQUEST_ID = "IMI-BUILD-20261229-001"
TASK_ID = "310f3ff0757d"
MAX_MANIFEST_BYTES = 16_384
MAX_PATCH_BYTES = 1_000_000
MAX_PATCHES = 20


class ExecutorError(RuntimeError):
    pass


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(workspace: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=workspace, check=True, capture_output=True,
        text=True, timeout=30,
    )
    return result.stdout.strip()


def validate_target_path(raw: str) -> str:
    path = PurePosixPath(raw)
    if path.is_absolute() or ".." in path.parts or not raw or raw.startswith("-"):
        raise ExecutorError("unsafe patch target path")
    normalized = path.as_posix()
    if not normalized.startswith(ALLOWED_PREFIXES):
        raise ExecutorError("patch target is outside IMI-only allowlist: " + normalized)
    if any(part.lower() in {"secrets", "credentials", "private"} for part in path.parts):
        raise ExecutorError("secret storage directories are forbidden")
    name = path.name.lower()
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        raise ExecutorError("environment secret files are forbidden")
    if path.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".p12", ".pfx"}:
        raise ExecutorError("runtime database or private-key files are forbidden")
    if name in {"id_rsa", "id_ed25519"} or any(x in name for x in ("secret", "credential", "token", "private-key")):
        raise ExecutorError("secret or credential file names are forbidden")
    return normalized


def parse_patch_targets(patch: str) -> list[str]:
    targets = set()
    if "new file mode 120000" in patch or "old mode 120000" in patch:
        raise ExecutorError("symbolic links are forbidden in IMI patch bundles")
    for line in patch.splitlines():
        if line.startswith("+++ "):
            value = line[4:].split("\t", 1)[0].strip()
            if value == "/dev/null":
                raise ExecutorError("file deletion is forbidden")
            if value.startswith("b/"):
                value = value[2:]
            targets.add(validate_target_path(value))
        elif line.startswith("--- "):
            value = line[4:].split("\t", 1)[0].strip()
            if value == "/dev/null":
                continue
            if value.startswith("a/"):
                value = value[2:]
            validate_target_path(value)
    if not targets:
        raise ExecutorError("patch contains no approved file targets")
    return sorted(targets)


def load_manifest(path: Path) -> dict:
    raw = path.read_bytes()
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ExecutorError("manifest exceeds size limit")
    data = json.loads(raw.decode("utf-8"))
    required = {"operation", "task_id", "request_id", "scope", "base_sha", "patches"}
    if not isinstance(data, dict) or set(data) != required:
        raise ExecutorError("manifest schema mismatch")
    if data["operation"] != "apply_approved_patch" or data["scope"] != "IMI_ONLY":
        raise ExecutorError("operation or scope is not allowlisted")
    if data["task_id"] != TASK_ID or data["request_id"] != REQUEST_ID:
        raise ExecutorError("manifest does not target the active IMI build task")
    if not isinstance(data["base_sha"], str) or not re.fullmatch(r"[0-9a-f]{40}", data["base_sha"]):
        raise ExecutorError("base_sha must be a full Git SHA")
    if not isinstance(data["patches"], list) or not 1 <= len(data["patches"]) <= MAX_PATCHES:
        raise ExecutorError("patch list is empty or exceeds limit")
    for item in data["patches"]:
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise ExecutorError("patch entry schema mismatch")
        rel = PurePosixPath(item["path"])
        if rel.is_absolute() or ".." in rel.parts or not item["path"].startswith(PATCH_ROOT + "/"):
            raise ExecutorError("patch file path is outside approved patch directory")
        if not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise ExecutorError("patch SHA256 is invalid")
    return data


def apply_bundle(workspace: Path, manifest_path: Path, output: Path) -> dict:
    workspace = workspace.resolve()
    manifest_path = manifest_path.resolve()
    output = output.resolve()
    if not workspace.is_dir() or output == workspace or workspace in output.parents:
        raise ExecutorError("invalid workspace/output relationship")
    if not manifest_path.is_file() or workspace not in manifest_path.parents:
        raise ExecutorError("manifest must be inside the disposable workspace")
    manifest = load_manifest(manifest_path)
    base_sha = git(workspace, "rev-parse", "HEAD")
    if base_sha != manifest["base_sha"]:
        raise ExecutorError("workspace HEAD does not match manifest base_sha")

    applied, all_targets = [], set()
    for item in manifest["patches"]:
        patch_path = (workspace / item["path"]).resolve()
        if workspace not in patch_path.parents or not patch_path.is_file():
            raise ExecutorError("patch file is missing or escapes workspace")
        raw = patch_path.read_bytes()
        if len(raw) > MAX_PATCH_BYTES or sha256_bytes(raw) != item["sha256"]:
            raise ExecutorError("patch size or SHA256 mismatch")
        targets = parse_patch_targets(raw.decode("utf-8"))
        all_targets.update(targets)
        check = subprocess.run(
            ["git", "apply", "--check", "--whitespace=error", str(patch_path)],
            cwd=workspace, capture_output=True, text=True, timeout=60,
        )
        if check.returncode:
            raise ExecutorError("git apply check failed: " + check.stderr[-2000:])
        apply = subprocess.run(
            ["git", "apply", "--whitespace=error", str(patch_path)],
            cwd=workspace, capture_output=True, text=True, timeout=60,
        )
        if apply.returncode:
            raise ExecutorError("git apply failed: " + apply.stderr[-2000:])
        applied.append({"path": item["path"], "sha256": item["sha256"], "targets": targets})

    # Include newly created, non-ignored files in the exact change set.
    # git diff omits untracked files unless they are marked intent-to-add.
    untracked = [
        target for target in git(workspace, "ls-files", "--others", "--exclude-standard").splitlines()
        if not target.startswith(".imi-commands/")
    ]
    for target in untracked:
        validate_target_path(target)
    if untracked:
        git(workspace, "add", "-N", "--", *untracked)

    changed = git(workspace, "diff", "--name-status", "HEAD").splitlines()
    actual = []
    for line in changed:
        parts = line.split("\t")
        if len(parts) != 2 or parts[0] not in {"A", "M"}:
            raise ExecutorError("deletion, rename, copy, or malformed change is forbidden")
        target = validate_target_path(parts[1])
        if (workspace / target).is_symlink():
            raise ExecutorError("symbolic link changes are forbidden")
        actual.append({"status": parts[0], "path": target})
    if not actual or {x["path"] for x in actual} - all_targets:
        raise ExecutorError("applied changes do not match the approved patch target list")

    git(workspace, "add", "--", *ALLOWED_PREFIXES)
    tree_sha = git(workspace, "write-tree")
    if not re.fullmatch(r"[0-9a-f]{40}", tree_sha):
        raise ExecutorError("failed to compute exact implementation tree SHA")
    receipt = {
        "status": "PATCH_APPLIED_IN_DISPOSABLE_WORKSPACE",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_id": manifest["task_id"],
        "request_id": manifest["request_id"],
        "scope": "IMI_ONLY",
        "base_sha": base_sha,
        "implementation_sha": tree_sha,
        "implementation_sha_kind": "git_tree_object",
        "patches": applied,
        "changed_files": actual,
        "execution": {
            "arbitrary_commands_from_manifest": False,
            "shell_execution_from_manifest": False,
            "git_commit_created": False,
            "git_push": False,
            "merge": False,
            "deployment": False,
            "elia_scope": "UNTOUCHED",
            "live_trading": "DISABLED",
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply hash-pinned IMI patches in an isolated workspace")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    receipt = apply_bundle(Path(args.workspace), Path(args.manifest), Path(args.output))
    print("PATCH_EXECUTOR_STATUS=" + receipt["status"])
    print("PATCH_EXECUTOR_TREE_SHA=" + receipt["implementation_sha"])
    print("PATCH_EXECUTOR_CHANGED_FILES=" + str(len(receipt["changed_files"])))
    print("PATCH_EXECUTOR_RECEIPT=" + args.output)
    print("GIT_COMMIT_PUSH_MERGE_DEPLOY=DISABLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
