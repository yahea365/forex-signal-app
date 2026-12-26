#!/usr/bin/env python3
"""Read-only multi-pass IMI source audit using the local Ollama Qwen model."""
from __future__ import annotations
import json, os, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path(__file__).resolve().parents[1]))
MODEL = os.environ.get("IMI_QWEN_MODEL", "qwen2.5-coder:3b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OUT = Path(os.environ.get("IMI_QWEN_AUDIT_DIR", str(ROOT / "docs" / "audits")))
OUT.mkdir(parents=True, exist_ok=True)
REPORT = OUT / f"QWEN_FULL_IMI_AUDIT_{time.strftime('%Y%m%d_%H%M%S', time.gmtime())}Z.md"

ROLE_CONTRACT = """IMI has FIVE independent signal families: SCALP, SWING, MULTI-DAY, FUTURE TURNING POINT, and OLLAMA AI. Ollama is family five; it independently analyzes and submits all four signal types directly to Chief. Chief approval turns its candidate into a confirmed signal tagged AI. Ollama also advises all organizational levels, managers, families, tools, scanners, analyzers, research/invention and quality/audit functions. Qwen is NOT a signal family and is NOT the broad adviser. Qwen2.5-Coder:3B is solely the Chief's Senior Chief Advisor and independent full-software auditor; its audit reports directly to Chief. Chief is final authority. AI must not autonomously publish, alter code/config, or place live trades. Live trading must remain disabled; paper trading only. Never invent live quotes, signals, win-rate, test evidence or successful deployment."""

INCLUDE = {".py", ".html", ".js", ".ts", ".tsx", ".kt", ".java", ".xml", ".json", ".yml", ".yaml", ".toml", ".ini", ".md", ".sh", ".gradle", ".properties"}
EXCLUDE_PARTS = {".git", ".venv", "venv", "node_modules", "build", "dist", "__pycache__", ".gradle", "reports", "data", "logs", "secrets", "credentials"}
MAX_FILES = 450
CHUNK_CHARS = 8500

def call(prompt: str, timeout: int = 900) -> str:
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "options": {"temperature": 0.1, "num_ctx": 16384}},).encode()
    req = urllib.request.Request(OLLAMA.rstrip("/") + "/api/generate", data=body, headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read().decode())
    return str(data.get("response", "")).strip()

# Confirm local model endpoint and exact model tag before running.
try:
    with urllib.request.urlopen(OLLAMA.rstrip("/") + "/api/tags", timeout=20) as response:
        tags = json.loads(response.read().decode()).get("models", [])
except Exception as exc:
    raise SystemExit(f"Qwen audit blocked: Ollama API unavailable at {OLLAMA}: {exc}")
if not any(m.get("name", "").split(":")[0] == MODEL.split(":")[0] and m.get("name", "") == MODEL for m in tags):
    raise SystemExit(f"Qwen audit blocked: exact model {MODEL} not installed. Installed tags: {[m.get('name') for m in tags]}")

files=[]
for p in ROOT.rglob("*"):
    if not p.is_file() or p.suffix.lower() not in INCLUDE: continue
    if any(part in EXCLUDE_PARTS for part in p.parts): continue
    if p.stat().st_size > 1_000_000: continue
    files.append(p)
files=sorted(files, key=lambda p: (0 if any(x in str(p).lower() for x in ("main.py", "professional_terminal", "dashboard", "signals.py", "specialist", "ollama", "qwen", "chief", "audit", "android", "manifest", "workflow")) else 1, str(p)))[:MAX_FILES]
manifest="\n".join(f"- {p.relative_to(ROOT)} ({p.stat().st_size} bytes)" for p in files)
chunks=[]
for p in files:
    text=p.read_text(encoding="utf-8", errors="replace")
    if not text.strip(): continue
    for n in range(0, len(text), CHUNK_CHARS):
        chunks.append((str(p.relative_to(ROOT)), n//CHUNK_CHARS+1, text[n:n+CHUNK_CHARS]))

header=f"# Qwen Full IMI Independent Audit\n\n- UTC: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n- Model: `{MODEL}` via local Ollama `{OLLAMA}`\n- Repository revision: `{os.environ.get('GITHUB_SHA','unknown')}`\n- Scope: {len(files)} source/config/doc files, {len(chunks)} code/content chunks\n- Mode: read-only audit; no source/config edits, no signal publication, no live trading\n\n## Organizational contract used\n\n{ROLE_CONTRACT}\n\n## Source inventory\n\n{manifest}\n\n## Findings by source chunk\n"
REPORT.write_text(header, encoding="utf-8")
findings=[]
for i,(path,part,content) in enumerate(chunks,1):
    prompt=("You are Qwen, the independent Chief-level IMI software auditor. Review the following exact source chunk, not hypotheticals. "
      "Identify concrete bugs/security risks/data integrity faults/unsafe trading or signal behavior/UI integration gaps/missing tests. "
      "Respect this organizational contract and note mismatches. Do not claim execution or inspect unseen files. If no issue, state 'No concrete finding in this chunk'. "
      "For each finding provide severity (CRITICAL/HIGH/MEDIUM/LOW), file and line/range if inferable, impact, evidence snippet or symbol, and minimal remediation. "
      "Check fail-closed handling of stale/no-market data, no synthetic signals, Chief approval, Ollama AI family and Qwen's Chief-only audit role.\n\n"
      f"ORG CONTRACT: {ROLE_CONTRACT}\n\nFILE: {path} (chunk {part})\n```\n{content}\n```\n")
    try:
        answer=call(prompt)
    except Exception as exc:
        answer=f"AUDIT_CALL_ERROR chunk={i} file={path}: {exc}"
    entry=f"\n### Chunk {i}/{len(chunks)} — `{path}` part {part}\n\n{answer}\n"
    with REPORT.open("a", encoding="utf-8") as f: f.write(entry)
    findings.append(f"[{i}] {path} part {part}: {answer[:2400]}")
    print(f"QWEN_AUDIT_PROGRESS {i}/{len(chunks)} {path}", flush=True)

synthesis_prompt=("Act as Qwen, independent Chief Advisor and full-system auditor. Synthesize only the findings provided below. "
  "Prioritize actionable, evidence-based defects; deduplicate; flag missing evidence and untested areas. Include: executive verdict, critical/high blockers, "
  "architecture and organizational-role correctness, data freshness/market-closed handling, signal validation/Chief gate, AI provider/model configuration, "
  "security/secrets/API access, persistence/database consistency, Android/WebView cold-start/blank-screen risks, UI-to-API wiring, paper ledger, observability/backups, "
  "test coverage, ordered remediation plan, and a Chief approval checklist. Distinguish source-level review from actual runtime/device verification. "
  "Never claim the app is complete, deployed, or bug-free based solely on code. Explicitly say Qwen did not edit code.\n\n"
  f"CONTRACT: {ROLE_CONTRACT}\n\nCHUNK FINDINGS:\n" + "\n\n".join(findings))
try:
    final=call(synthesis_prompt, timeout=1200)
except Exception as exc:
    final=f"SYNTHESIS_CALL_ERROR: {exc}\nSee all per-chunk findings above; synthesis was not completed."
with REPORT.open("a", encoding="utf-8") as f:
    f.write("\n## Qwen executive synthesis and Chief report\n\n"+final+"\n")
print(f"QWEN_AUDIT_REPORT={REPORT}", flush=True)
print(f"QWEN_AUDIT_CHUNKS={len(chunks)}", flush=True)
print("QWEN_AUDIT_READ_ONLY=true", flush=True)
