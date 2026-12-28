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

ROLE_CONTRACT = """AUTHORITATIVE IMI CHARTER: IMI-CHARTER-2026-001. The Chief is the sole final authority for approval/rejection of every signal and every new operational tool. Four independent signal families are SCALP, SWING, MULTI-DAY, and FUTURE TURNING POINT. QWEN and Ollama together form ONE fifth AI family; they advise all four family managers and all tools, but cannot approve/publish signals, add tools, change code/configuration, or trade live without explicit authorization. A separate external second AI is the Chief's senior independent evaluator/adviser and is NOT part of family five. Until that external AI is active, Qwen may temporarily perform this audit/evaluator task only; this temporary assignment does not change Qwen's permanent family-five membership. No AI bypasses Chief approval. Live trading stays disabled; paper trading is limited to Chief-approved signals. Never invent live quotes, signals, win rates, test evidence, or successful deployment."""

SPECIAL_NAMES = {"Dockerfile", "Containerfile", "Makefile", "GNUmakefile", "Procfile", "Caddyfile", "Justfile"}
INCLUDE = {".py", ".pyi", ".html", ".htm", ".jinja", ".j2", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".vue", ".svelte", ".css", ".scss", ".sass", ".less", ".kt", ".kts", ".java", ".xml", ".json", ".jsonc", ".yml", ".yaml", ".toml", ".ini", ".md", ".sh", ".bash", ".zsh", ".gradle", ".properties", ".dart", ".swift", ".c", ".h", ".cc", ".cpp", ".hpp", ".go", ".rs", ".sql", ".graphql", ".gql", ".proto", ".tf", ".dockerignore", ".conf"}
EXCLUDE_PARTS = {".git", ".venv", "venv", "node_modules", "build", "dist", "__pycache__", ".gradle", "reports", "data", "logs", "secrets", "credentials"}
MAX_FILES = 0  # 0 means no file-count cap; audit every eligible repository file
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

# Restrict the audit to IMI-owned source and explicitly IMI-named workflows/docs.
# The parent repository also contains unrelated ELIA projects; never read those trees.
IMI_SOURCE_ROOTS = {"independent_market_intelligence", "imi-android", "imi-android-shell"}

def is_imi_scope(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    parts = relative.parts
    if not parts:
        return False
    if parts[0] in IMI_SOURCE_ROOTS:
        return True
    if len(parts) >= 3 and parts[0] == ".github" and parts[1] == "workflows":
        return path.name.startswith("imi-") and path.suffix in {".yml", ".yaml"}
    if parts[0] == "docs":
        return path.name.startswith(("IMI", "AUTONOMOUS_IMI"))
    return False

files=[]
for p in ROOT.rglob("*"):
    if not p.is_file() or not is_imi_scope(p): continue
    if (p.suffix.lower() not in INCLUDE and p.name not in SPECIAL_NAMES): continue
    if any(part in EXCLUDE_PARTS for part in p.parts): continue
    files.append(p)
files=sorted(files, key=lambda p: (0 if any(x in str(p).lower() for x in ("main.py", "professional_terminal", "dashboard", "signals.py", "specialist", "ollama", "qwen", "chief", "audit", "android", "manifest", "workflow")) else 1, str(p)))
if MAX_FILES: files=files[:MAX_FILES]
CHARTER_PATH = ROOT / "independent_market_intelligence" / "docs" / "IMI-CHARTER-2026-001.md"
CHARTER_TEXT = CHARTER_PATH.read_text(encoding="utf-8", errors="replace") if CHARTER_PATH.is_file() else "ERROR: approved charter file not found in audited checkout."
manifest="\n".join(f"- {p.relative_to(ROOT)} ({p.stat().st_size} bytes)" for p in files)
chunks=[]
for p in files:
    text=p.read_text(encoding="utf-8", errors="replace")
    if not text.strip(): continue
    for n in range(0, len(text), CHUNK_CHARS):
        chunks.append((str(p.relative_to(ROOT)), n//CHUNK_CHARS+1, text[n:n+CHUNK_CHARS]))

header=f"# Qwen Full IMI Independent Audit\n\n- UTC: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n- Model: `{MODEL}` via local Ollama `{OLLAMA}`\n- Repository revision: `{os.environ.get('GITHUB_SHA','unknown')}`\n- Scope: {len(files)} eligible IMI-only files, {len(chunks)} code/content chunks\n- File cap: none (MAX_FILES=0)\n- Charter file present: {CHARTER_PATH.is_file()}\n- Mode: read-only audit; no source/config edits, no signal publication, no live trading\n\n## Organizational contract used\n\n{ROLE_CONTRACT}\n\n## Authoritative approved charter (full text)\n\n{CHARTER_TEXT}\n\n## Source inventory\n\n{manifest}\n\n## Findings by source chunk\n"
REPORT.write_text(header, encoding="utf-8")
findings=[]
for i,(path,part,content) in enumerate(chunks,1):
    prompt=("You are Qwen, the independent Chief-level IMI software auditor. Review the following exact source chunk, not hypotheticals. "
      "Identify concrete bugs/security risks/data integrity faults/unsafe trading or signal behavior/UI integration gaps/missing tests. "
      "Respect this organizational contract and note mismatches. Do not claim execution or inspect unseen files. If no issue, state 'No concrete finding in this chunk'. "
      "For each finding provide severity (CRITICAL/HIGH/MEDIUM/LOW), file and line/range if inferable, impact, evidence snippet or symbol, and minimal remediation. "
      "Check fail-closed handling of stale/no-market data, no synthetic signals, Chief approval, QWEN+Ollama together as family five, and the separate external AI evaluator. Treat Qwen's current audit assignment as temporary only. Use the complete approved charter included in the report as the governing source.\n\n"
      f"ORG CONTRACT: {ROLE_CONTRACT}\n\nAPPROVED CHARTER: {CHARTER_TEXT}\n\nFILE: {path} (chunk {part})\n```\n{content}\n```\n")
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
  "architecture and organizational-role correctness against IMI-CHARTER-2026-001, data freshness/market-closed handling, signal validation/Chief gate, AI provider/model configuration, "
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
