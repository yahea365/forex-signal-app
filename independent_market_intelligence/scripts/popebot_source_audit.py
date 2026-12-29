#!/usr/bin/env python3
"""Read-only source audit of the installed Popebot CLI/package; never launches an agent."""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

HOME = Path.home()
POPEBOT_ROOT = HOME / "popebot-imi"
SEARCH_ROOTS = [
    HOME / ".local" / "lib" / "node_modules",
    HOME / ".local" / "share" / "npm" / "lib" / "node_modules",
    HOME / ".npm-global" / "lib" / "node_modules",
    HOME / ".local" / "lib" / "python3.11" / "site-packages",
]
PATTERNS = {
    "base_branch_control": re.compile(r"base[_-]?branch|baseBranch|target[_-]?branch|targetBranch|default[_-]?branch|defaultBranch", re.I),
    "auto_merge": re.compile(r"AUTO_MERGE|autoMerge|auto_merge", re.I),
    "agent_job_api": re.compile(r"create-agent-job|createAgentJob|create_agent_job", re.I),
    "pull_request_creation": re.compile(r"createPullRequest|createPull|/pulls|pulls/", re.I),
    "merge_execution": re.compile(r"mergePullRequest|mergeable|AUTO_MERGE|autoMerge", re.I),
    "git_push_or_pr": re.compile(r"gh pr create|gh api .*pulls|git push|pull_request|pull-requests", re.I),
}
SENSITIVE_LINE = re.compile(r"token|secret|password|api[_-]?key|private[_-]?key", re.I)


def package_roots() -> list[Path]:
    found = []
    cli = shutil.which("thepopebot")
    if cli:
        p = Path(cli).resolve()
        for parent in p.parents:
            if (parent / "package.json").is_file():
                try:
                    data = json.loads((parent / "package.json").read_text(encoding="utf-8"))
                    if "popebot" in str(data.get("name", "")).lower():
                        found.append(parent)
                except Exception:
                    pass
    for root in SEARCH_ROOTS:
        if not root.is_dir():
            continue
        for manifest in root.glob("*/package.json"):
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                if "popebot" in str(data.get("name", "")).lower():
                    found.append(manifest.parent)
            except Exception:
                continue
    unique = []
    seen = set()
    for p in found:
        if p not in seen:
            unique.append(p)
            seen.add(p)
    return unique


def scan(root: Path, hits: list[dict]) -> None:
    count = 0
    for path in root.rglob("*"):
        relative_parts = path.relative_to(root).parts
        if not path.is_file() or any(x in relative_parts for x in (".git", "__pycache__")) or "node_modules" in relative_parts[:-1]:
            continue
        if path.suffix.lower() not in {".js", ".cjs", ".mjs", ".ts", ".py", ".json", ".md", ".yaml", ".yml"}:
            continue
        count += 1
        if count > 2500:
            break
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        for number, line in enumerate(lines, 1):
            if SENSITIVE_LINE.search(line):
                continue
            for key, pattern in PATTERNS.items():
                if pattern.search(line):
                    hits.append({
                        "kind": key,
                        "file": str(path.relative_to(root)),
                        "line": number,
                        "evidence": line.strip()[:220],
                    })
                    if len(hits) >= 160:
                        return


def source_context(root: Path) -> list[dict]:
    ranges = {
        "api/index.js": [(75, 105)],
        "lib/tools/create-agent-job.js": [(40, 180)],
        "lib/tools/docker.js": [(1, 180)],
        "templates/.github/workflows/auto-merge.yml": [(1, 180)],
        "templates/agent-job/SYSTEM.md": [(1, 100)],
        "templates/agent-job/CLAUDE.md.template": [(1, 100)],
        "templates/skills-library/agent-job-background/agent-job-background.js": [(1, 100)],
        "lib/code/actions.js": [(275, 310), (670, 705)],
        "api/index.js": [(495, 515)],
        "setup/lib/targets.mjs": [(35, 50)],
        "lib/chat/actions.js": [(1348, 1370)],
    }
    output = []
    for rel, spans in ranges.items():
        path = root / rel
        if not path.is_file():
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for start, end in spans:
            selected = []
            for number in range(start, min(end, len(lines)) + 1):
                line = lines[number - 1]
                if SENSITIVE_LINE.search(line):
                    line = "[REDACTED_SENSITIVE_LINE]"
                selected.append(f"{number}: {line[:240]}")
            output.append({"file": rel, "start": start, "end": min(end, len(lines)), "lines": selected})
    return output


def main() -> int:
    roots = package_roots()
    hits = []
    for root in roots:
        scan(root, hits)
    code_hits = [h for h in hits if h["file"].endswith((".js", ".cjs", ".mjs", ".ts", ".py"))]
    base_hits = [h for h in code_hits if h["kind"] == "base_branch_control"]
    merge_hits = [h for h in code_hits if h["kind"] == "auto_merge"]
    report = {
        "popebot_cli": shutil.which("thepopebot") or "NOT_FOUND",
        "package_roots": [str(x) for x in roots],
        "source_files_scanned": bool(roots),
        "base_branch_override": "FOUND_IN_CODE" if base_hits else ("NOT_FOUND_IN_SCANNED_CODE" if roots else "UNKNOWN_PACKAGE_SOURCE"),
        "auto_merge_references": merge_hits[:30],
        "base_branch_references": base_hits[:50],
        "agent_job_api_references": [h for h in code_hits if h["kind"] == "agent_job_api"][:30],
        "pull_request_creation_references": [h for h in code_hits if h["kind"] == "pull_request_creation"][:50],
        "merge_execution_references": [h for h in code_hits if h["kind"] == "merge_execution"][:50],
        "git_push_or_pr_references": [h for h in code_hits if h["kind"] == "git_push_or_pr"][:80],
        "related_files": [
            str(p.relative_to(root)) for root in roots for p in root.rglob("*")
            if p.is_file() and any(term in str(p.relative_to(root)).lower() for term in ("agent-job", "webhook", "pull-request", "merge"))
            and not any(part in p.relative_to(root).parts for part in ("node_modules", ".git", "__pycache__"))
        ][:120],
        "source_contexts": [source_context(root) for root in roots],
        "worker_launch_performed": False,
        "files_modified": False,
        "secrets_printed": False,
    }
    out = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "imi-command"
    out.mkdir(parents=True, exist_ok=True)
    (out / "POPEBOT_SOURCE_AUDIT.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("POPEBOT_PACKAGE_SOURCE=" + ("FOUND" if roots else "NOT_FOUND"))
    print("POPEBOT_BASE_BRANCH_OVERRIDE=" + report["base_branch_override"])
    print("POPEBOT_AUTO_MERGE_CODE_REFERENCES=" + str(len(merge_hits)))
    print("POPEBOT_SOURCE_AUDIT_FILE=" + str(out / "POPEBOT_SOURCE_AUDIT.json"))
    print("WORKER_LAUNCH=NO")
    print("FILES_MODIFIED=NO")
    print("SECRET_VALUES=NOT_PRINTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
