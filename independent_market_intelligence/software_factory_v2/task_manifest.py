from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from .engine import create_task, get_task

REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,80}$")
ALLOWED_KEYS = {"operation", "request_id", "title", "goal", "scope"}


def dispatch_manifest(db_path: str | Path, manifest_path: str | Path) -> dict:
    raw = Path(manifest_path).read_bytes()
    if len(raw) > 16_384:
        raise ValueError("manifest exceeds 16 KiB")
    manifest = json.loads(raw.decode("utf-8"))
    if not isinstance(manifest, dict) or set(manifest) != ALLOWED_KEYS:
        raise ValueError("manifest schema mismatch")
    if manifest["operation"] != "create_task":
        raise ValueError("operation is not allowlisted")
    if manifest["scope"] != "IMI_ONLY":
        raise ValueError("only IMI_ONLY scope is accepted")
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
    task_id = create_task(db_path, title, goal, actor="IMI Gateway", request_id=request_id)
    task = get_task(db_path, task_id)
    return {
        "status": "accepted",
        "request_id": request_id,
        "manifest_sha256": manifest_sha,
        "task": task,
        "note": "Task entered at INTAKE. No code execution or repository mutation was performed.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch a strictly validated IMI factory task manifest")
    parser.add_argument("--db", required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args(argv)
    result = dispatch_manifest(args.db, args.manifest)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
