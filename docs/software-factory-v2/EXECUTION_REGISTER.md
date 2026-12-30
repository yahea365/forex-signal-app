# Software Factory V2 — Central Execution Register

**Program:** Software Factory V2  
**Product lane:** IMI (one product lane; generalization follows IMI delivery)  
**Active request:** `IMI-BUILD-20261229-001`  
**Active task:** `310f3ff0757d`  
**Working branch:** `imi/popebot-qwen-workbench`  
**Target branch:** `independent-market-intelligence/bootstrap`  
**Last updated:** 2026-12-30

## Current state

| Area | State | Evidence / note |
|---|---|---|
| Factory V2 engine and runner gateway | IMPLEMENTED | Dedicated Runner and immutable v2 runtime |
| Chief architecture decision | APPROVED | Architecture blob SHA `3311664414bed4060a9a1a3a8f81623ab9b29c3e`; approval commit `13dc3eb26dd60261a055269a599a06715b15e25a` |
| Chief implementation authorization | APPROVED | Approval command commit `3030add22a3a774aa7fcf1ac992410913f4c9ca3` |
| WP-00A reuse/gap matrix | IMPLEMENTED IN TEMPORARY WORKSPACE | `docs/imi-build/IMI_EXISTING_BASELINE_AUDIT.md`; one-file, documentation-only change |
| Task implementation SHA | CORRECTION REQUIRED | Stored SHA `8cc5a5057bdef8b8a5815a98c07a779b95ce2f4f` came from duplicate application; canonical one-application SHA `f5fd8c87d3333482a6622ee731b53a9132428ebf` |
| Engineering review | BLOCKED BY SHA MISMATCH | Review reconstruction artifact from run `52716117869` records the canonical SHA |
| Independent QA of Factory V2 | PASS (prior revision) | 35 tests passed; run `52717688336` is the latest QA run before the final metadata-command edits; rerun required |
| Qwen | PAUSED ⏸️ | No Qwen calls or mandatory Qwen gates permitted |
| IMI full implementation | IN_PROGRESS | Only WP-00A has been implemented so far |
| Release / merge / deployment | NOT STARTED | Requires exact-SHA review, QA, Chief release approval; no automatic merge or deployment |

## Append-only decision and execution history

1. **2026-12-30 — Architecture approval:** Chief approved the exact IMI target architecture. The approval authorizes entry into implementation only.
2. **2026-12-30 — First bounded execution:** WP-00A documentation patch was executed in a disposable workspace. No persistent IMI checkout, ELIA files, live trading settings, or production services were modified.
3. **2026-12-30 — Defect found:** The execution workflow called a helper that already applied the patch and then called the patch executor a second time. The insertion-only patch therefore produced a different tree SHA from the one reconstructed by review and QA.
4. **2026-12-30 — Workflow correction committed:** The duplicate executor invocation was removed. A Chief-authenticated, append-only SHA correction operation was added to bind the task to the single-application tree and remove the superseded Qwen-required text from the task goal.
5. **2026-12-30 — Factory QA:** 35 Factory V2 unit tests passed on source revision `872fca73c42027a1813ffd033244db23985525a8`. A fresh QA run is required after the latest workflow and metadata changes.

## Immediate execution sequence

1. Run fresh Factory V2 QA on the latest source.
2. Execute the Chief-authenticated correction manifest: old SHA `8cc5a5057bdef8b8a5815a98c07a779b95ce2f4f` → canonical SHA `f5fd8c87d3333482a6622ee731b53a9132428ebf`; update the task goal so Qwen is explicitly paused and not a required gate.
3. Re-run deterministic independent engineering review against the canonical SHA.
4. Run full independent IMI QA against the same SHA.
5. Submit exact review/QA evidence to Chief for release decision.
6. Only after explicit Chief approval, prepare the IMI-only delivery bundle for human review.

## Permanent safety boundaries

- Qwen remains PAUSED; do not call Ollama/Qwen or make it a gate.
- No ELIA QUANT, ELIA98, or YK65 changes.
- No live trading, automatic signal publication, automatic commit/push/merge, or production deployment.
- No arbitrary shell commands from manifests; patch paths remain IMI-only and SHA-pinned.
- All consequential transitions must be authenticated, append-only audited, and tied to exact evidence.
- Keep this register current after every material commit, test, decision, blocker, or stage transition. Never overwrite historical entries.
