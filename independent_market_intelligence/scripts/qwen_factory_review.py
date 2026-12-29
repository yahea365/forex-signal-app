#!/usr/bin/env python3
"""Evidence-bound, read-only Qwen review of IMI Software Factory v2."""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path(__file__).resolve().parents[2]))
MODEL = os.environ.get("IMI_QWEN_MODEL", "qwen2.5-coder:3b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://172.18.0.1:11434").rstrip("/")
OUT = Path(os.environ.get("IMI_QWEN_REVIEW_DIR", os.environ.get("RUNNER_TEMP", "/tmp")))
FILES = [
    "independent_market_intelligence/software_factory_v2/engine.py",
    "independent_market_intelligence/software_factory_v2/task_manifest.py",
    "independent_market_intelligence/software_factory_v2/cli.py",
    "independent_market_intelligence/software_factory_v2/test_cli.py",
]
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
                "file": {"type": "string", "enum": FILES},
                "line": {"type": "integer", "minimum": 1},
                "evidence": {"type": "string", "minLength": 8, "maxLength": 80},
                "impact": {"type": "string"},
                "fix": {"type": "string"},
            },
        }},
        "security_checks": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["check", "result", "file", "line", "evidence"],
            "properties": {
                "check": {"type": "string"},
                "result": {"type": "string", "enum": ["PASS", "FAIL", "NOT_REVIEWED"]},
                "file": {"type": "string", "enum": FILES},
                "line": {"type": "integer", "minimum": 1},
                "evidence": {"type": "string"},
            },
        }},
        "test_gaps": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 220}},
        "authority": {"type": "string", "enum": ["ADVISORY_ONLY_NOT_CHIEF_APPROVAL"]},
    },
}

def ollama_version() -> tuple[int, int, int]:
    with urllib.request.urlopen(OLLAMA + "/api/version", timeout=15) as response:
        value = json.loads(response.read().decode("utf-8")).get("version", "0.0.0")
    parts = []
    for token in str(value).split(".")[:3]:
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits or 0))
    return tuple((parts + [0, 0, 0])[:3])


def call(prompt: str, output_format: object) -> str:
    payload = json.dumps({
        "model": MODEL, "prompt": prompt, "stream": False, "format": output_format,
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1000, "repeat_penalty": 1.15},
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA + "/api/generate", data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as response:
        data = json.loads(response.read().decode("utf-8"))
    answer = str(data.get("response", "")).strip()
    if not answer:
        raise RuntimeError("Qwen returned an empty review")
    return answer

def evidence_is_real(item: dict, sources: dict[str, list[str]]) -> bool:
    rel = item.get("file")
    line = item.get("line")
    snippet = item.get("evidence", "").strip()
    if rel not in sources or type(line) is not int or line < 1 or line > len(sources[rel]) or not 8 <= len(snippet) <= 80:
        return False
    source_line = sources[rel][line - 1].strip()
    return bool(source_line) and snippet in source_line

def main() -> int:
    chunks, sources = [], {}
    digest = hashlib.sha256()
    for rel in FILES:
        path = ROOT / rel
        if not path.is_file():
            raise SystemExit("Required factory source missing: " + rel)
        raw = path.read_bytes()
        digest.update(rel.encode("utf-8") + b"\0" + raw)
        lines = raw.decode("utf-8", errors="replace").splitlines()
        sources[rel] = lines
        if len(raw) > 18000:
            raise SystemExit("Review file exceeds bounded input size: " + rel)
        numbered = "\n".join(f"{i+1}: {line}" for i, line in enumerate(lines))
        chunks.append(f"FILE: {rel}\n{numbered}")
    with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=15) as response:
        tags = json.loads(response.read().decode("utf-8")).get("models", [])
    if not any(x.get("name") == MODEL for x in tags):
        raise SystemExit("Exact Qwen model not available: " + MODEL)

    version = ollama_version()
    output_format = "json"
    prompt = (
        "Return exactly one compact JSON object using this schema: " + json.dumps(SCHEMA, separators=(",", ":")) + ". "
        "Review only the four supplied core source and test files. Do not write a report, date, audience, compliance claim, summary, or markdown. "
        "Return at most 2 concrete findings and exactly 3 distinct security checks: role_and_chief_authentication (must cite engine.py), manifest_scope_and_idempotency (must cite task_manifest.py), and cli_authority_boundary (must cite cli.py or test_cli.py). Each finding/check "
        "must cite one exact FILE path, one 1-based line number, and a literal substring copied from "
        "that exact source line (8-80 characters). Never invent or paraphrase evidence. If uncertain, "
        "use NOT_REVIEWED. Focus on role/actor spoofing, Chief authentication, state transitions, "
        "append-only audit, optimistic concurrency, idempotency, manifest scope/schema, CLI authority, "
        "and shell/code injection. Do not flag a missing required environment variable as a vulnerability when the program fails closed. Do not flag JSON parsing or malformed input rejection as a vulnerability. Do not repeat a check under different names. A PASS verdict "
        "requires zero findings, zero gaps, and all three checks PASS. Otherwise use PASS_WITH_NOTES "
        "or BLOCKED. Authority is fixed to ADVISORY_ONLY_NOT_CHIEF_APPROVAL.\n\n"
        + "\n\n---\n\n".join(chunks)
    )
    answer = call(prompt, output_format)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "QWEN_FACTORY_RAW.txt").write_text(answer + "\n", encoding="utf-8")
    required = {"verdict", "findings", "security_checks", "test_gaps", "authority"}
    reason = ""
    try:
        review = json.loads(answer)
        if not isinstance(review, dict) or set(review) != required:
            raise ValueError("schema keys mismatch")
        if review["verdict"] not in {"PASS", "PASS_WITH_NOTES", "BLOCKED"}:
            raise ValueError("invalid verdict")
        if review["authority"] != "ADVISORY_ONLY_NOT_CHIEF_APPROVAL":
            raise ValueError("authority mismatch")
        if not isinstance(review["findings"], list) or not isinstance(review["security_checks"], list) or len(review["security_checks"]) != 3 or len(review["findings"]) > 2 or not isinstance(review["test_gaps"], list):
            raise ValueError("invalid review arrays")
        check_names = [x.get("check") for x in review["security_checks"] if isinstance(x, dict)]
        if len(set(check_names)) != 3 or set(check_names) != {"role_and_chief_authentication", "manifest_scope_and_idempotency", "cli_authority_boundary"} or any(not isinstance(x, str) or not x.strip() for x in check_names):
            raise ValueError("security check names must be three distinct non-empty strings")
        for item in review["findings"]:
            if set(item) != {"severity", "file", "line", "evidence", "impact", "fix"}:
                raise ValueError("finding schema mismatch")
            if item.get("severity") not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} or not item.get("impact") or not item.get("fix"):
                raise ValueError("finding fields are invalid")
        for item in review["security_checks"]:
            expected_file = {
                "role_and_chief_authentication": "independent_market_intelligence/software_factory_v2/engine.py",
                "manifest_scope_and_idempotency": "independent_market_intelligence/software_factory_v2/task_manifest.py",
                "cli_authority_boundary": {
                    "independent_market_intelligence/software_factory_v2/cli.py",
                    "independent_market_intelligence/software_factory_v2/test_cli.py",
                },
            }[item.get("check")]
            if item.get("file") not in (expected_file if isinstance(expected_file, set) else {expected_file}):
                raise ValueError("security check cited the wrong source file")
            if set(item) != {"check", "result", "file", "line", "evidence"}:
                raise ValueError("security check schema mismatch")
            if item.get("result") not in {"PASS", "FAIL", "NOT_REVIEWED"}:
                raise ValueError("security check result is invalid")
        for item in review["findings"] + review["security_checks"]:
            if not evidence_is_real(item, sources):
                raise ValueError("evidence does not match the cited source line")
        if any(not isinstance(x, str) for x in review["test_gaps"]):
            raise ValueError("test_gaps must contain strings")
        failed_checks = any(x.get("result") != "PASS" for x in review["security_checks"])
        serious_findings = any(x.get("severity") in {"HIGH", "CRITICAL"} for x in review["findings"])
        if review["verdict"] == "PASS" and (failed_checks or serious_findings or review["findings"] or review["test_gaps"]):
            raise ValueError("PASS requires zero findings, zero test gaps, and all checks PASS")
        if review["verdict"] == "PASS_WITH_NOTES" and (failed_checks or serious_findings):
            raise ValueError("PASS_WITH_NOTES cannot contain failed checks or high/critical findings")
    except Exception as exc:
        reason = str(exc)
        review = {
            "verdict": "BLOCKED",
            "findings": [],
            "security_checks": [{
                "check": "structured evidence validation",
                "result": "FAIL",
                "file": FILES[0],
                "line": 1,
                "evidence": sources[FILES[0]][0].strip(),
            }] * 3,
            "test_gaps": ["Qwen output failed schema or source-line evidence validation: " + reason],
            "authority": "ADVISORY_ONLY_NOT_CHIEF_APPROVAL",
        }
    report = OUT / "QWEN_FACTORY_V2_REVIEW.md"
    report.write_text(
        "# Qwen Independent Factory v2 Review\n\n"
        f"- UTC: {datetime.now(timezone.utc).isoformat()}\n"
        f"- Model: {MODEL}\n"
        f"- Ollama version: {'.'.join(map(str, version))}\n"
        f"- Structured output mode: JSON_MODE_WITH_LOCAL_SCHEMA_VALIDATION (Ollama {'.'.join(map(str, version))})\n"
        f"- Source revision: {os.environ.get('GITHUB_SHA', 'unknown')}\n"
        f"- Source bundle SHA256: {digest.hexdigest()}\n"
        "- Mode: read-only; exact-source-line evidence validation enabled\n"
        "- Authority: advisory only; not Chief approval\n\n"
        + json.dumps(review, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    json_report = OUT / "QWEN_FACTORY_REVIEW.json"
    json_payload = {
        "status": review["verdict"],
        "source_sha": os.environ.get("GITHUB_SHA", "unknown"),
        "source_bundle_sha256": digest.hexdigest(),
        "model": MODEL,
        "ollama_version": ".".join(map(str, version)),
        "authority": review["authority"],
        "findings": review["findings"],
        "security_checks": review["security_checks"],
        "test_gaps": review["test_gaps"],
    }
    json_report.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("QWEN_FACTORY_REVIEW=COMPLETED")
    print("QWEN_FACTORY_REVIEW_FILE=" + str(report))
    print("QWEN_FACTORY_REVIEW_JSON=" + str(json_report))
    print("QWEN_FACTORY_REVIEW_SHA256=" + hashlib.sha256(report.read_bytes()).hexdigest())
    print("QWEN_VERDICT=" + review["verdict"])
    print("QWEN_FINDINGS=" + str(len(review["findings"])))
    print("QWEN_AUTHORITY=ADVISORY_ONLY")
    if reason:
        print("QWEN_VALIDATION_BLOCK_REASON=" + reason)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
