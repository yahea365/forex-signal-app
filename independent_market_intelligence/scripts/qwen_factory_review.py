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
    "independent_market_intelligence/scripts/install_software_factory_v2.py",
]

def call(prompt: str) -> str:
    payload = json.dumps({
        "model": MODEL, "prompt": prompt, "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 8192},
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
        "You are Qwen, the independent read-only engineering reviewer for IMI Software Factory v2. "
        "Review only the source provided. Do not edit code and do not claim runtime facts not evidenced here. "
        "Check: role separation; Chief identity cannot be spoofed; stage-transition graph; append-only audit; "
        "optimistic concurrency; request idempotency; manifest schema and IMI-only scope; arbitrary command/shell "
        "injection; secret handling; runner isolation; release immutability; test adequacy; failure/rollback behavior. "
        "Report concrete findings with severity, file, evidence, impact and minimal fix. End with verdict PASS, "
        "PASS_WITH_NOTES or BLOCKED. State clearly that your output is advisory and not Chief approval.\n\n"
        "IMI RULES: Popebot is PM/executor only; Qwen is independent reviewer only; QA is separate; Chief is final "
        "approval authority. No auto commit/push/merge/deploy, no ELIA changes, no live trading.\n\n"
        + "\n\n---\n\n".join(chunks)
    )
    answer = call(prompt)
    OUT.mkdir(parents=True, exist_ok=True)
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
        + answer + "\n",
        encoding="utf-8",
    )
    print("QWEN_FACTORY_REVIEW=COMPLETED")
    print("QWEN_FACTORY_REVIEW_FILE=" + str(report))
    print("QWEN_FACTORY_REVIEW_SHA256=" + hashlib.sha256(report.read_bytes()).hexdigest())
    print("QWEN_AUTHORITY=ADVISORY_ONLY")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
