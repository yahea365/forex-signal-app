#!/usr/bin/env python3
"""Read-only, bounded Qwen review of the IMI Software Factory v2 implementation."""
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
    "independent_market_intelligence/software_factory_v2/cli.py",
    "independent_market_intelligence/software_factory_v2/task_manifest.py",
    "independent_market_intelligence/software_factory_v2/test_engine.py",
    "independent_market_intelligence/software_factory_v2/test_task_manifest.py",
    "independent_market_intelligence/software_factory_v2/test_cli.py",
    "independent_market_intelligence/scripts/install_software_factory_v2.py",
    "independent_market_intelligence/scripts/qa_factory_v2.py",
]

def call(prompt: str) -> str:
    payload = json.dumps({
        "model": MODEL, "prompt": prompt, "stream": False, "format": "json",
        "options": {"temperature": 0.1, "num_ctx": 8192, "num_predict": 1200},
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

def main() -> int:
    chunks = []
    digest = hashlib.sha256()
    for rel in FILES:
        path = ROOT / rel
        if not path.is_file():
            raise SystemExit("Required factory source missing: " + rel)
        raw = path.read_bytes()
        digest.update(rel.encode("utf-8") + b"\0" + raw)
        text = raw.decode("utf-8", errors="replace")
        if len(text) > 24000:
            raise SystemExit("Review file exceeds bounded input size: " + rel)
        chunks.append(f"FILE: {rel}\n\n{text}")
    with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=15) as response:
        tags = json.loads(response.read().decode("utf-8")).get("models", [])
    if not any(x.get("name") == MODEL for x in tags):
        raise SystemExit("Exact Qwen model not available: " + MODEL)
    prompt = (
        "You are the independent Qwen engineering reviewer for IMI Software Factory v2. "
        "Do not edit code. Do not infer runtime facts. Review the supplied source and tests only. "
        "Return VALID JSON ONLY, with no markdown fences and no prose outside JSON. "
        "Required keys: verdict, findings, security_checks, test_gaps, authority. "
        "verdict must be PASS, PASS_WITH_NOTES, or BLOCKED. "
        "findings must be an array of objects with severity, file, evidence, impact, and fix. "
        "security_checks must contain at least 8 objects with check, result, and evidence. "
        "test_gaps must be an array. authority must equal ADVISORY_ONLY_NOT_CHIEF_APPROVAL. "
        "Do NOT answer with only PASS. If no findings, return an empty findings array and explain each "
        "security check with source evidence. Review role spoofing for every role; Chief authentication; "
        "state transition graph; audit immutability; optimistic concurrency; request idempotency; "
        "manifest validation; shell/code injection; secret exposure; release immutability; CLI authority; "
        "test independence; and rollback behavior.\n\n"
        "IMI governance: Popebot is PM/executor only; Qwen is read-only reviewer; QA is independent; "
        "Chief is final approval authority. No automatic commit, push, merge, deploy, ELIA changes, "
        "signal publication, or live trading.\n\n"
        + "\n\n---\n\n".join(chunks)
    )
    answer = call(prompt)
    OUT.mkdir(parents=True, exist_ok=True)
    raw_path = OUT / "QWEN_FACTORY_RAW.txt"
    raw_path.write_text(answer + "\\n", encoding="utf-8")
    required = {"verdict", "findings", "security_checks", "test_gaps", "authority"}
    structured = True
    reason = ""
    try:
        review = json.loads(answer)
    except json.JSONDecodeError as exc:
        structured = False
        reason = "unstructured response: " + str(exc)
        review = {}
    if structured and (
        not isinstance(review, dict)
        or set(review) != required
        or review.get("verdict") not in {"PASS", "PASS_WITH_NOTES", "BLOCKED"}
        or not isinstance(review.get("findings"), list)
        or not isinstance(review.get("security_checks"), list)
        or len(review.get("security_checks", [])) < 8
        or not isinstance(review.get("test_gaps"), list)
        or review.get("authority") != "ADVISORY_ONLY_NOT_CHIEF_APPROVAL"
    ):
        structured = False
        reason = "response did not satisfy the required review schema"
    if not structured:
        review = {
            "verdict": "BLOCKED",
            "findings": [{
                "severity": "MEDIUM",
                "file": "Qwen response",
                "evidence": answer[:1200],
                "impact": "An unstructured or incomplete response cannot be treated as an independent engineering review.",
                "fix": "Repeat the review with a model/output format that satisfies the evidence schema.",
            }],
            "security_checks": [
                {"check": "structured review output", "result": "FAIL", "evidence": reason},
                {"check": "role spoofing", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "Chief authentication", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "stage transitions", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "append-only audit", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "request idempotency", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "manifest validation", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "CLI role authority", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
                {"check": "immutable release packaging", "result": "NOT_REVIEWED", "evidence": "No structured evidence returned."},
            ],
            "test_gaps": ["Qwen did not provide a complete structured review; human review remains required."],
            "authority": "ADVISORY_ONLY_NOT_CHIEF_APPROVAL",
        }
    report = OUT / "QWEN_FACTORY_V2_REVIEW.md"
    report.write_text(
        "# Qwen Independent Factory v2 Review\n\n"
        f"- UTC: {datetime.now(timezone.utc).isoformat()}\n"
        f"- Model: {MODEL}\n"
        f"- Ollama endpoint: {OLLAMA}\n"
        f"- Source revision: {os.environ.get('GITHUB_SHA', 'unknown')}\n"
        f"- Source bundle SHA256: {digest.hexdigest()}\n"
        "- Mode: read-only; no code changes\n"
        "- Authority: advisory only; not Chief approval\n\n"
        + json.dumps(review, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("QWEN_FACTORY_REVIEW=COMPLETED")
    print("QWEN_FACTORY_REVIEW_FILE=" + str(report))
    print("QWEN_FACTORY_REVIEW_SHA256=" + hashlib.sha256(report.read_bytes()).hexdigest())
    print("QWEN_VERDICT=" + review["verdict"])
    print("QWEN_FINDINGS=" + str(len(review["findings"])))
    print("QWEN_AUTHORITY=ADVISORY_ONLY")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
