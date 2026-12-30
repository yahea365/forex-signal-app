#!/usr/bin/env python3
"""Read-only, evidence-bound Qwen review of a bounded IMI implementation patch."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import subprocess

MODEL = os.environ.get("IMI_QWEN_MODEL", "qwen2.5-coder:3b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://172.18.0.1:11434").rstrip("/")
OUT = Path(os.environ.get("IMI_QWEN_REVIEW_DIR", "/tmp"))
ALLOWED = ("independent_market_intelligence/", "docs/imi-build/")
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "findings", "security_checks", "test_gaps", "authority"],
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "PASS_WITH_NOTES", "BLOCKED"]},
        "findings": {"type": "array", "maxItems": 2, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["severity", "file", "line", "evidence", "impact", "fix"],
            "properties": {
                "severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                "file": {"type": "string"}, "line": {"type": "integer", "minimum": 1},
                "evidence": {"type": "string", "minLength": 8, "maxLength": 80},
                "impact": {"type": "string", "maxLength": 220},
                "fix": {"type": "string", "maxLength": 220},
            },
        }},
        "security_checks": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["check", "result", "file", "line", "evidence"],
            "properties": {
                "check": {"type": "string"}, "result": {"type": "string", "enum": ["PASS", "FAIL", "NOT_REVIEWED"]},
                "file": {"type": "string"}, "line": {"type": "integer", "minimum": 1},
                "evidence": {"type": "string", "minLength": 8, "maxLength": 80},
            },
        }},
        "test_gaps": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 220}},
        "authority": {"type": "string", "enum": ["ADVISORY_ONLY_NOT_CHIEF_APPROVAL"]},
    },
}


def git_tree_sha(workspace: Path) -> str:
    return subprocess.run(["git", "write-tree"], cwd=workspace, check=True, capture_output=True, text=True, timeout=30).stdout.strip()


def call(prompt: str) -> str:
    payload = json.dumps({
        "model": MODEL, "prompt": prompt, "stream": False, "format": "json",
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1000, "repeat_penalty": 1.15},
    }).encode("utf-8")
    request = urllib.request.Request(OLLAMA + "/api/generate", data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        result = json.loads(response.read().decode("utf-8"))
    answer = str(result.get("response", "")).strip()
    if not answer:
        raise RuntimeError("Qwen returned an empty task review")
    return answer


def main() -> int:
    parser = argparse.ArgumentParser(description="Review an IMI implementation tree without write access")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    workspace = Path(args.workspace).resolve()
    receipt_path = Path(args.receipt).resolve()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("status") != "PATCH_APPLIED_IN_DISPOSABLE_WORKSPACE" or receipt.get("scope") != "IMI_ONLY":
        raise SystemExit("invalid patch execution receipt")
    implementation_sha = receipt.get("implementation_sha", "")
    if not re.fullmatch(r"[0-9a-f]{40}", implementation_sha) or git_tree_sha(workspace) != implementation_sha:
        raise SystemExit("implementation tree SHA mismatch")
    changed = receipt.get("changed_files", [])
    if not isinstance(changed, list) or not changed or len(changed) > 20:
        raise SystemExit("changed file list is empty or exceeds review limit")

    sources, chunks = {}, []
    digest = hashlib.sha256()
    total_bytes = 0
    for item in changed:
        rel = item.get("path", "")
        if not isinstance(rel, str) or not rel.startswith(ALLOWED) or ".." in Path(rel).parts:
            raise SystemExit("review file outside IMI allowlist")
        path = (workspace / rel).resolve()
        if workspace not in path.parents or not path.is_file():
            raise SystemExit("changed source file missing or escapes workspace")
        raw = path.read_bytes()
        total_bytes += len(raw)
        if len(raw) > 20_000 or total_bytes > 60_000:
            raise SystemExit("changed source bundle exceeds Qwen review size limit")
        lines = raw.decode("utf-8", errors="replace").splitlines()
        sources[rel] = lines
        digest.update(rel.encode("utf-8") + b"\0" + raw)
        chunks.append("FILE: " + rel + "\n" + "\n".join(f"{i+1}: {line}" for i, line in enumerate(lines)))

    with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=15) as response:
        tags = json.loads(response.read().decode("utf-8")).get("models", [])
    if not any(x.get("name") == MODEL for x in tags):
        raise SystemExit("exact Qwen review model unavailable")
    prompt = (
        "Review this exact changed IMI source bundle only. Return one compact JSON object matching this schema: "
        + json.dumps(SCHEMA, separators=(",", ":")) + ". Return at most two concrete findings and exactly three distinct checks named scope_and_secret_isolation, authority_and_trading_safety, and data_integrity_and_tests. "
        "Each finding/check must cite an exact supplied file, a 1-based line number, and an 8-80 character literal substring from that exact line. "
        "Do not invent evidence. Do not flag malformed input rejection or missing env vars that fail closed. "
        "Review: IMI-only scope and path isolation; secrets and privilege boundaries; data integrity and provenance; "
        "Chief/AI authority separation; no live trading or signal publication; tests and acceptance coverage. "
        "Mark NOT_REVIEWED if evidence is insufficient. PASS requires zero findings, zero gaps, and all three checks PASS. "
        "Authority is ADVISORY_ONLY_NOT_CHIEF_APPROVAL.\n\n"
        + "\n\n---\n\n".join(chunks)
    )
    answer = call(prompt)
    OUT = Path(args.output_dir)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "IMI_TASK_QWEN_RAW.txt").write_text(answer + "\n", encoding="utf-8")
    required = {"verdict", "findings", "security_checks", "test_gaps", "authority"}
    reason = ""
    try:
        review = json.loads(answer)
        if not isinstance(review, dict) or set(review) != required:
            raise ValueError("review schema keys mismatch")
        if review["verdict"] not in {"PASS", "PASS_WITH_NOTES", "BLOCKED"} or review["authority"] != "ADVISORY_ONLY_NOT_CHIEF_APPROVAL":
            raise ValueError("review verdict or authority invalid")
        if not isinstance(review["findings"], list) or len(review["findings"]) > 2 or not isinstance(review["security_checks"], list) or len(review["security_checks"]) != 3:
            raise ValueError("review array size invalid")
        if not isinstance(review["test_gaps"], list) or len(review["test_gaps"]) > 3 or any(not isinstance(x, str) for x in review["test_gaps"]):
            raise ValueError("test gaps invalid")
        names = [x.get("check") for x in review["security_checks"] if isinstance(x, dict)]
        if len(set(names)) != 3 or set(names) != {"scope_and_secret_isolation", "authority_and_trading_safety", "data_integrity_and_tests"} or any(not isinstance(x, str) or not x.strip() for x in names):
            raise ValueError("security check names must be distinct")
        for item in review["findings"]:
            if set(item) != {"severity", "file", "line", "evidence", "impact", "fix"} or item.get("severity") not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
                raise ValueError("finding schema invalid")
        for item in review["security_checks"]:
            if set(item) != {"check", "result", "file", "line", "evidence"} or item.get("result") not in {"PASS", "FAIL", "NOT_REVIEWED"}:
                raise ValueError("security check schema invalid")
        for item in review["findings"] + review["security_checks"]:
            rel, line, snippet = item.get("file"), item.get("line"), item.get("evidence", "").strip()
            if rel not in sources or type(line) is not int or line < 1 or line > len(sources[rel]) or not 8 <= len(snippet) <= 80 or snippet not in sources[rel][line-1].strip():
                raise ValueError("source-line evidence mismatch")
        failed = any(x["result"] != "PASS" for x in review["security_checks"])
        serious = any(x["severity"] in {"HIGH", "CRITICAL"} for x in review["findings"])
        if review["verdict"] == "PASS" and (failed or serious or review["findings"] or review["test_gaps"]):
            raise ValueError("PASS conflicts with findings, gaps, or failed checks")
        if review["verdict"] == "PASS_WITH_NOTES" and (failed or serious):
            raise ValueError("PASS_WITH_NOTES conflicts with failed checks or serious findings")
    except Exception as exc:
        reason = str(exc)
        review = {
            "verdict": "BLOCKED", "findings": [],
            "security_checks": [{
                "check": "local evidence validation", "result": "FAIL",
                "file": next(iter(sources)), "line": 1,
                "evidence": sources[next(iter(sources))][0][:80] or "source line empty",
            }] * 3,
            "test_gaps": ["Qwen task review rejected by local schema/evidence validator: " + reason],
            "authority": "ADVISORY_ONLY_NOT_CHIEF_APPROVAL",
        }
    report = {
        "status": review["verdict"],
        "source_sha": implementation_sha,
        "source_bundle_sha256": digest.hexdigest(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "authority": review["authority"],
        "findings": review["findings"],
        "security_checks": review["security_checks"],
        "test_gaps": review["test_gaps"],
    }
    output = OUT / "IMI_TASK_QWEN_REVIEW.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("IMI_TASK_QWEN_STATUS=" + report["status"])
    print("IMI_TASK_QWEN_SOURCE_SHA=" + implementation_sha)
    print("IMI_TASK_QWEN_JSON=" + str(output))
    if reason:
        print("IMI_TASK_QWEN_BLOCK_REASON=" + reason)
    if report["status"] == "BLOCKED":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
