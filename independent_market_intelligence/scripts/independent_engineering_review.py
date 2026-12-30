from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic independent engineering review")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    source_sha = receipt.get("implementation_sha")
    if not isinstance(source_sha, str) or len(source_sha) != 40 or any(c not in "0123456789abcdef" for c in source_sha):
        raise SystemExit("invalid implementation SHA in patch receipt")

    findings = []
    checked = 0
    for path in sorted(workspace.rglob("*")):
        if path.is_symlink():
            findings.append({"severity": "BLOCKER", "path": str(path.relative_to(workspace)), "message": "symlink found in reconstructed workspace"})
            continue
        if not path.is_file() or path.suffix != ".py":
            continue
        rel = path.relative_to(workspace).as_posix()
        if not (rel.startswith("independent_market_intelligence/") or rel.startswith("imi-android/") or rel.startswith("docs/imi-build/")):
            findings.append({"severity": "BLOCKER", "path": rel, "message": "file outside IMI patch allowlist"})
            continue
        checked += 1
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        except (SyntaxError, UnicodeDecodeError) as exc:
            findings.append({"severity": "BLOCKER", "path": rel, "message": "Python syntax/encoding validation failed: " + type(exc).__name__})

    if checked == 0:
        findings.append({"severity": "BLOCKER", "path": ".", "message": "no Python source files were reviewed"})

    status = "FAIL" if any(item["severity"] == "BLOCKER" for item in findings) else "PASS"
    report = {
        "review_type": "DETERMINISTIC_INDEPENDENT_ENGINEERING_REVIEW",
        "reviewer": "Independent Engineering Reviewer",
        "status": status,
        "source_sha": source_sha,
        "python_files_checked": checked,
        "findings": findings,
        "limitations": [
            "This deterministic review checks workspace boundaries, symlinks, text decoding, and Python AST syntax only.",
            "It is not an AI review, semantic correctness proof, security certification, or substitute for human review."
        ]
    }
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = out / "IMI_TASK_ENGINEERING_REVIEW.json"
    target.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    report["report_sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
