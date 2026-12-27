#!/usr/bin/env python3
"""Bounded, read-only weekly Qwen advisory review for IMI.

This intentionally does not run the unbounded whole-repository audit. It reads a
small, deterministic sample of recently changed source and governance files.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path(__file__).resolve().parents[1]))
MODEL = os.environ.get("IMI_QWEN_MODEL", "qwen2.5-coder:3b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OUT = Path(os.environ.get("IMI_QWEN_WEEKLY_DIR", str(ROOT / "weekly-qwen-review")))
OUT.mkdir(parents=True, exist_ok=True)
REPORT = OUT / f"QWEN_WEEKLY_IMI_REVIEW_{time.strftime('%Y%m%d_%H%M%S', time.gmtime())}Z.md"
MAX_FILES = 6
MAX_CHARS_PER_FILE = 2200
CALL_TIMEOUT_SECONDS = 240

EXCLUDED = {".git", ".venv", "venv", "node_modules", "build", "dist", "__pycache__", "data", "logs", "secrets", "credentials"}
ALLOWED = {".py", ".html", ".js", ".java", ".kt", ".yml", ".yaml", ".toml", ".md", ".sh", ".json", ".sql"}
PINNED = [
    "docs/audits/IMI_AUDIT_REGISTER_2026-12-27.md",
    "independent_market_intelligence/docs/IMI-CHARTER-2026-001.md",
]

def eligible(value: str) -> bool:
    path = Path(value)
    return not any(part in EXCLUDED for part in path.parts) and (path.suffix.lower() in ALLOWED or path.name in {"Dockerfile", "Caddyfile"})

def changed_files() -> list[str]:
    result = subprocess.run(
        ["git", "log", "--since=7 days", "--name-only", "--pretty=format:"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    ordered = []
    seen = set()
    for raw in result.stdout.splitlines():
        name = raw.strip()
        if name and name not in seen and eligible(name) and (ROOT / name).is_file():
            seen.add(name)
            ordered.append(name)
    return ordered

def excerpt(path: Path) -> str:
    content = path.read_text(encoding="utf-8", errors="replace")
    if len(content) <= MAX_CHARS_PER_FILE:
        return content
    half = MAX_CHARS_PER_FILE // 2
    return content[:half] + "\n...[middle omitted by bounded weekly review]...\n" + content[-half:]

def call_qwen(prompt: str) -> str:
    body = json.dumps({
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 800},
    }).encode()
    request = urllib.request.Request(
        OLLAMA.rstrip("/") + "/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=CALL_TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode())
    return str(payload.get("response", "")).strip()

with urllib.request.urlopen(OLLAMA.rstrip("/") + "/api/tags", timeout=15) as response:
    models = json.loads(response.read().decode()).get("models", [])
if not any(item.get("name") == MODEL for item in models):
    raise SystemExit(f"Weekly Qwen review blocked: exact model {MODEL} is not installed; no fallback will be used.")

# Do not invoke the CPU-only model when the VPS is already under memory/swap pressure.
def mem_kib(name: str) -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith(name + ":"):
            return int(line.split()[1])
    return 0

load1 = float(Path("/proc/loadavg").read_text().split()[0])
mem_available_kib = mem_kib("MemAvailable")
swap_free_kib = mem_kib("SwapFree")
if swap_free_kib < 512 * 1024 or mem_available_kib < 1536 * 1024 or load1 > 1.5:
    REPORT.write_text(
        "# IMI Weekly Qwen Advisory Review\n\n"
        f"- UTC: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n"
        f"- Revision: {os.environ.get('GITHUB_SHA', 'unknown')}\n"
        f"- Model: {MODEL} (not invoked)\n"
        f"- Resource guard: DEFERRED_RESOURCE_PRESSURE (load1={load1:.2f}, "
        f"MemAvailable={mem_available_kib} KiB, SwapFree={swap_free_kib} KiB)\n"
        "- No model generation was started. Ollama was not stopped or modified.\n"
        "- Chief should retry only after VPS memory/swap headroom is restored.\n",
        encoding="utf-8",
    )
    print(f"QWEN_WEEKLY_REPORT={REPORT}")
    print("QWEN_WEEKLY_STATUS=DEFERRED_RESOURCE_PRESSURE")
    print("QWEN_WEEKLY_MODEL_INVOKED=false")
    raise SystemExit(0)

selected = []
for name in PINNED:
    if (ROOT / name).is_file() and name not in selected:
        selected.append(name)
for name in changed_files():
    if name not in selected and len(selected) < MAX_FILES:
        selected.append(name)
if len(selected) > MAX_FILES:
    selected = selected[:MAX_FILES]

blocks = []
for name in selected:
    blocks.append(f"\n### {name}\n\n```\n{excerpt(ROOT / name)}\n```\n")
revision = os.environ.get("GITHUB_SHA", "unknown")
prompt = (
    "You are Qwen, the advisory fifth AI family of Independent Market Intelligence. "
    "This is a bounded weekly review, not a full-project audit. Review only the supplied excerpts. "
    "Do not infer unseen code or claim runtime tests. Identify at most five concrete, evidence-backed "
    "risks or improvements. Focus on Chief approval boundaries, signal/data freshness, security, "
    "and whether recent changes have test evidence. If evidence is insufficient, say NOT VERIFIED. "
    "Do not publish signals, authorize tools, change code, or recommend live trading. "
    "Chief retains final authority. Qwen is advisory only.\n\n"
    f"Revision: {revision}\nModel: {MODEL}\nFiles reviewed: {len(selected)} (maximum {MAX_FILES})\n"
    "Resource limits: one model request, 4096 context tokens, 800 generated tokens, 240-second request timeout.\n"
    + "\n".join(blocks)
)
answer = call_qwen(prompt)
REPORT.write_text(
    "# IMI Weekly Qwen Advisory Review\n\n"
    f"- UTC: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n"
    f"- Revision: `{revision}`\n"
    f"- Model: `{MODEL}` via local Ollama\n"
    f"- Files reviewed: {len(selected)} / maximum {MAX_FILES}\n"
    "- Mode: bounded, read-only, advisory; no code/config changes, no signals, no trading\n"
    "- Status: REVIEW_COMPLETED; runtime and device behavior remain NOT VERIFIED by this report\n\n"
    "## Files reviewed\n\n"
    + "\n".join(f"- `{name}`" for name in selected)
    + "\n\n## Qwen findings for Chief review\n\n"
    + answer + "\n",
    encoding="utf-8",
)
print(f"QWEN_WEEKLY_REPORT={REPORT}")
print(f"QWEN_WEEKLY_FILES={len(selected)}")
print("QWEN_WEEKLY_READ_ONLY=true")
