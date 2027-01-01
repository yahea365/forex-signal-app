from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .engine import create_task, get_task

REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,80}$")
PROJECT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
REPO_FULL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
ALLOWED_KEYS = {"operation", "request_id", "title", "goal", "scope", "project_id", "repo_full_name"}
REQUIRED_KEYS = {"operation", "request_id", "title", "goal", "scope"}


def dispatch_manifest_data(
    db_path: str | Path,
    manifest: dict[str, Any],
    *,
    actor: str = "IMI Gateway",
    user_id: str | None = None,
    channel: str | None = None,
    chat_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(manifest, dict) or not REQUIRED_KEYS.issubset(manifest) or not set(manifest).issubset(ALLOWED_KEYS):
        raise ValueError("manifest schema mismatch")
    raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(raw) > 16_384:
        raise ValueError("manifest exceeds 16 KiB")
    if manifest["operation"] != "create_task":
        raise ValueError("operation is not allowlisted")
    scope = manifest["scope"]
    project_id = manifest.get("project_id", "imi")
    repo_full_name = manifest.get("repo_full_name")
    if scope == "IMI_ONLY":
        if project_id != "imi" or repo_full_name not in (None, ""):
            raise ValueError("IMI_ONLY manifests cannot select another project or repository")
        repo_full_name = None
    elif scope == "FACTORY_PROJECT":
        if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
            raise ValueError("invalid project_id")
        if repo_full_name is not None and (
            not isinstance(repo_full_name, str) or not REPO_FULL_NAME.fullmatch(repo_full_name)
        ):
            raise ValueError("invalid repo_full_name")
    else:
        raise ValueError("scope is not allowlisted")
    request_id = manifest["request_id"]
    title = manifest["title"]
    goal = manifest["goal"]
    if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
        raise ValueError("invalid request_id")
    if not isinstance(title, str) or not title.strip() or len(title) > 160:
        raise ValueError("invalid title")
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 2000:
        raise ValueError("invalid goal")
    manifest_sha = hashlib.sha256(raw).hexdigest()
    task_id, created = create_task(
        db_path, title, goal, actor=actor, request_id=request_id,
        scope=scope, project_id=project_id, repo_full_name=repo_full_name,
        created_by_user_id=user_id, created_by_channel=channel, created_by_chat_id=chat_id,
        evidence={"manifest_sha256": manifest_sha}, return_created=True,
    )
    task = get_task(db_path, task_id)
    return {
        "status": "accepted" if created else "duplicate",
        "created": created,
        "request_id": request_id,
        "manifest_sha256": manifest_sha,
        "task": task,
        "note": "Task entered at INTAKE. No code execution or repository mutation was performed.",
    }


def dispatch_manifest(db_path: str | Path, manifest_path: str | Path) -> dict[str, Any]:
    raw = Path(manifest_path).read_bytes()
    if len(raw) > 16_384:
        raise ValueError("manifest exceeds 16 KiB")
    manifest = json.loads(raw.decode("utf-8"))
    return dispatch_manifest_data(db_path, manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch a strictly validated Factory V2 task manifest")
    parser.add_argument("--db", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args(argv)
    result = dispatch_manifest(args.db, args.manifest)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
