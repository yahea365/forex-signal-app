# IMI SQLite to PostgreSQL Migration Plan — 2026-12-27

Status: **DESIGN ONLY — NOT EXECUTED**  
Target: `imi_research` PostgreSQL database on the IMI VPS  
Source: 36 runtime SQLite databases under `/home/imi-runner/imi-runtime/data`

## 1. Verified source inventory

Read-only diagnostic run `52075087947` inventoried 36 SQLite databases. Every file returned `PRAGMA quick_check=ok`. The inventory contains 40 application tables across the 36 files. No row contents were read by the schema inventory.

| SQLite file | Application table(s) |
|---|---|
| `chief_signal_decisions.sqlite3` | `chief_signal_decisions` |
| `context_evidence.sqlite3` | `context_receipts` |
| `evidence_content_verifications.sqlite3` | `evidence_content_verifications` |
| `exit_plans_future_turning_point.sqlite3` | `family_exit_plans` |
| `exit_plans_multi_day.sqlite3` | `family_exit_plans` |
| `exit_plans_scalp.sqlite3` | `family_exit_plans` |
| `exit_plans_swing.sqlite3` | `family_exit_plans` |
| `experiments.sqlite3` | `experiments` |
| `family_manager_signal_decisions.sqlite3` | `family_manager_decisions` |
| `final_chain_evaluations.sqlite3` | `final_chain_evaluations` |
| `independent_ai_family.sqlite3` | `ai_candidates`, `ai_chief_reviews` |
| `independent_reviews.sqlite3` | `independent_reviews` |
| `invention_assessments.sqlite3` | `invention_assessments` |
| `inventions.sqlite3` | `inventions` |
| `math_verifications.sqlite3` | `math_verification_receipts` |
| `multiplicity_assessments.sqlite3` | `multiplicity_assessments` |
| `multiplicity_families.sqlite3` | `multiplicity_families` |
| `nightly_executive_reports.sqlite3` | `nightly_executive_reports` |
| `organization_reports.sqlite3` | `family_manager_reports` |
| `organization_self_audits.sqlite3` | `organization_self_audits` |
| `outcome_ledger.sqlite3` | `outcome_events` |
| `paper_trading.sqlite3` | `paper_replays` |
| `parameter_candidate_evidence.sqlite3` | `parameter_candidate_evidence` |
| `parameter_grid_preregistrations.sqlite3` | `parameter_grid_preregistrations` |
| `power.sqlite3` | `power_assessments`, `power_preregistrations` |
| `provenance_attestations.sqlite3` | `source_license_attestations` |
| `sandbox_oos_runs.sqlite3` | `sandbox_oos_runs` |
| `scientific_assessments.sqlite3` | `scientific_assessments` |
| `scientific_preregistrations.sqlite3` | `scientific_preregistrations` |
| `signals.sqlite3` | `signals` |
| `snapshots.sqlite3` | `market_snapshots` |
| `specialist_evidence.sqlite3` | `specialist_evidence` |
| `studies.sqlite3` | `study_assessments`, `study_preregistrations` |
| `tool_evidence.sqlite3` | `tool_evidence` |
| `tool_specialization.sqlite3` | `tool_profiles`, `tool_specialization_evidence` |
| `weekly_quality_office.sqlite3` | `weekly_quality_reports` |

Important verified gaps:

- `paper_trading.sqlite3` contains only `paper_replays`; it does not contain open positions, position events, or a central transaction ledger.
- Chief decisions and family-manager decisions are separate source ledgers. The application code branch now shares the Chief decision registry across organization and Paper Trading APIs; the data stores remain distinct for manager vs Chief decisions.
- The PostgreSQL custom dump from the fresh backup restored into a temporary PostgreSQL 12 cluster, but contained zero application tables. The current PostgreSQL target is therefore not a populated copy of the SQLite source.
- Redis responds to `PING`; AOF is disabled and RDB save rules are configured. Redis queue ownership and recovery semantics need a separate decision.

The complete read-only column/type metadata is in the redacted CI log for run `52075087947`. No application row data was copied or exposed in that inventory.

## 2. Non-destructive migration design

1. **Approval and freeze point.** Obtain explicit approval before any production database writes, schema creation, dual-write, service restart, or cutover. Keep all 36 SQLite source files unchanged.
2. **Backup prerequisites.** Require a fresh local archive, successful SQLite restore, populated PostgreSQL restore test, and off-VPS backup. The current local archive and SQLite restore passed; offsite backup and a populated PostgreSQL restore remain incomplete.
3. **Schema snapshot.** Store a versioned manifest containing each source file, table, column order, SQLite declared type, nullability, primary-key flag, indexes, triggers, and foreign keys. Re-run the manifest immediately before migration and reject drift.
4. **Shadow target.** Create an isolated PostgreSQL schema such as `imi_shadow_20261227`; do not overwrite public schemas or existing objects. Preserve source database identity in a `source_db` column or migration manifest so same-named tables (for example the four family exit-plan tables) cannot collide.
5. **Type mapping.** Use conservative mappings: SQLite INTEGER → BIGINT, REAL → DOUBLE PRECISION, TEXT → TEXT, BLOB → BYTEA. Preserve JSON payloads as TEXT initially; only promote to JSONB after parse validation and a reversible transformation. Preserve timestamp strings byte-for-byte until timezone semantics are documented.
6. **Transactional copy.** Migrate one source database at a time in a PostgreSQL transaction. Use stable primary keys and idempotent upserts only where the source key contract proves them safe. Never infer a unique key from a JSON payload.
7. **Parity proof.** For each source database and table, compare source/target row counts and a deterministic SHA-256 over canonical ordered rows. Also compare primary keys, indexes, nullability, uniqueness, triggers, and foreign-key behavior. A row-count match alone is insufficient.
8. **Shadow-read period.** Add a feature-flagged read adapter and compare PostgreSQL shadow reads with SQLite results. Keep SQLite as the authoritative writer until all parity checks pass.
9. **Restore and rollback drill.** Restore the migrated PostgreSQL dump into a second temporary cluster; run application contract tests and failure-injection tests. Roll back by disabling the shadow adapter; do not delete SQLite.
10. **Cutover approval.** Only after parity, load, security and restore acceptance should a separately approved deployment switch the authoritative repository to PostgreSQL. Retain the original SQLite files read-only; do not remove components under the add-only principle.

## 3. Acceptance criteria

- All 36 SQLite databases and all 40 inventoried tables have a signed schema manifest.
- Source and target row counts and canonical content checksums match for every table.
- All indexes, uniqueness constraints, primary keys, nullability and required triggers are preserved or explicitly redesigned with documented equivalence.
- All application repository tests pass against PostgreSQL; no hidden SQLite fallback is used.
- Backup and full restore succeed for a populated PostgreSQL target; offsite restore is independently demonstrated.
- Shadow-read parity passes for at least one full operational review cycle before cutover.
- Rollback is tested and does not delete or mutate source SQLite data.
- Chief approval remains the only signal activation authority; AI remains advisory; live trading stays disabled.

## 4. Explicitly out of scope until separate design approval

- Creating paper-position/open-position tables. The current Paper Trading store has only replay records; position accounting needs a separate event model, lot/contract specification, fee schedule, mark-to-market policy and Chief-approved entry policy.
- Changing Redis persistence mode or queue semantics.
- Deleting, renaming or consolidating SQLite databases.
- Any production migration, dual-write activation, application restart, or cutover.

## 5. Current disposition

**IMI-013 / IMI-016: B — approval and additional prerequisites required.**  
The source inventory is read-only and healthy, but the PostgreSQL target is empty. No migration or production database write has been performed.