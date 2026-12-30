#!/usr/bin/env python3
"""Create a checksummed IMI-only delivery bundle after exact-SHA review and QA."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ALLOWED_PREFIXES = ("independent_market_intelligence/", "imi-android/", "docs/imi-build/")
ALLOWED_ROOT_FILES = {
    "requirements.txt", "requirements-runtime.txt", "pyproject.toml",
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
}
EXCLUDED_PARTS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules",
    ".pytest_cache", ".mypy_cache", "secrets", "logs", "backups", "runtime_data", "artifacts",
}
EXCLUDED_SUFFIXES = {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".p12", ".pfx"}


def file_sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_member(rel: str) -> bool:
    p = PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or any(part in EXCLUDED_PARTS for part in p.parts):
        return False
    lower_name = p.name.lower()
    if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example") or p.name in {".DS_Store", "id_rsa", "id_ed25519", "test-results.xml", "coverage.xml", ".coverage"}:
        return False
    if any(term in lower_name for term in ("secret", "credential", "token", "private-key")):
        return False
    if p.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    return rel.startswith(ALLOWED_PREFIXES) or rel in ALLOWED_ROOT_FILES


def main() -> int:
    parser = argparse.ArgumentParser(description="Package a reviewed IMI-only source delivery")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--review-report", required=True)
    parser.add_argument("--qa-report", required=True)
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9a-f]{40}", args.source_sha):
        raise SystemExit("source-sha must be a full 40-character Git SHA")
    workspace = Path(args.workspace).resolve()
    output = Path(args.output).resolve()
    if not workspace.is_dir() or output == workspace or workspace in output.parents:
        raise SystemExit("invalid workspace/output relationship")
    review_path = Path(args.review_report).resolve()
    qa_path = Path(args.qa_report).resolve()
    if not review_path.is_file() or not qa_path.is_file():
        raise SystemExit("review and QA reports are required")
    review = json.loads(review_path.read_text(encoding="utf-8"))
    qa = json.loads(qa_path.read_text(encoding="utf-8"))
    if review.get("source_sha") != args.source_sha or review.get("status") not in {"PASS", "PASS_WITH_NOTES"}:
        raise SystemExit("review must pass and bind to exact source SHA")
    if review.get("review_type") != "DETERMINISTIC_INDEPENDENT_ENGINEERING_REVIEW" or review.get("reviewer") != "Independent Engineering Reviewer":
        raise SystemExit("independent non-Qwen engineering review identity is missing or invalid")
    if review.get("test_gaps"):
        raise SystemExit("independent engineering review contains unresolved test gaps")
    if qa.get("source_sha") != args.source_sha or qa.get("status") != "PASS":
        raise SystemExit("QA must pass and bind to exact source SHA")
    if qa.get("authority") != "INDEPENDENT_QA" or qa.get("test_exit_code") != 0 or qa.get("bandit_exit_code") != 0 or qa.get("dependency_audit_exit_code") != 0 or qa.get("static_security_scan") != "PASS":
        raise SystemExit("independent QA evidence is incomplete")

    files = []
    excluded = 0
    for path in sorted(workspace.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(workspace).as_posix()
        if not safe_member(rel):
            excluded += 1
            continue
        files.append({"path": rel, "sha256": file_sha(path), "bytes": path.stat().st_size})
    if not any(x["path"].startswith("independent_market_intelligence/") for x in files):
        raise SystemExit("no IMI source files found in delivery workspace")
    if not any(x["path"].startswith("docs/imi-build/") for x in files):
        raise SystemExit("IMI build specification documents missing from delivery workspace")

    manifest = {
        "status": "DELIVERED_FOR_CHIEF_REVIEW",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sha": args.source_sha,
        "review_status": review["status"],
        "qa_status": qa["status"],
        "live_trading": "DISABLED",
        "auto_commit_push_merge_deploy": "DISABLED",
        "scope": "IMI_ONLY",
        "file_count": len(files),
        "excluded_file_count": excluded,
        "files": files,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for item in files:
            archive.write(workspace / item["path"], item["path"])
        archive.writestr("DELIVERY_MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        archive.write(review_path, "evidence/INDEPENDENT_ENGINEERING_REVIEW.json")
        archive.write(qa_path, "evidence/QA_REPORT.json")
    print("DELIVERY_STATUS=DELIVERED_FOR_CHIEF_REVIEW")
    print("DELIVERY_FILE_COUNT=" + str(len(files)))
    print("DELIVERY_SHA256=" + file_sha(output))
    print("DELIVERY_OUTPUT=" + str(output))
    print("AUTO_MERGE_DEPLOY_LIVE_TRADING=DISABLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
