# A-CHAM Migration Manifest v1

The assurance store uses SQLite and seven ordered, non-destructive, idempotent
migrations. The existing runtime state schema is executed first when an empty
database is opened, then each unapplied assurance migration runs in its own
transaction.

| Migration ID | From | To | Affected tables | Compatibility |
| --- | --- | --- | --- | --- |
| `001_a_cham_method_enablement` | legacy runtime tables or empty base | `a-cham-runtime-assurance-v1` | `state_events` altered with nullable fields; eight A-CHAM tables and indexes/triggers created; ledger recorded | existing rows retained; no drops or destructive rewrite |
| `002_actah_graph_snapshots` | applied 001 store or empty migration sequence | `a-cham-actah-graph-storage-v1` | immutable `actah_graph_snapshots`, FK/unique constraints and indexes/triggers | all Prompt 2/3 rows retained; no table alteration/drop |
| `003_dependency_compiler_audit` | applied 001/002 store or empty migration sequence | `a-cham-dependency-compiler-storage-v1` | immutable `dependency_compilation_runs` and `dependency_candidates`, FKs, unique compilation identity and audit indexes | all prior rows/tables retained; no table alteration/drop |
| `004_invalidation_runs` | applied 001-003 store or empty migration sequence | `a-cham-invalidation-storage-v1` | immutable `invalidation_runs`, `invalidation_object_changes`, `certificate_revocations`, FKs, identity constraints and indexes | all prior records retained; certificates use the existing one-way revocation update only |
| `005_mode_selection_runs` | applied 001-004 store or empty migration sequence | `a-cham-mode-selection-storage-v1` | immutable `mode_selection_runs`, `mode_decisions`, trace/analysis payloads, FKs and identity constraints | all Prompt 1-6 records retained; PlanVersion/propagation/certificates are read only |
| `006_marp_repair_runs` | applied 001-005 store or empty migration sequence | `a-cham-marp-storage-v1` | immutable `marp_problems`, `repair_runs`, `repair_candidates`, `repair_solutions`, `repair_verification_results`, FKs, semantic identities and audit indexes | all Prompt 1-7 records retained; accepted repair appends a new PlanVersion/dependency/certificate/ACTAH lineage in one service transaction |
| `007_selective_reverification` | applied 001-006 store or empty migration sequence | `a-cham-reverification-storage-v1` | v2 semantic cache fields/indexes; immutable semantic diff, scope, run, reuse decision, cache decision, incremental result and equivalence tables | all Prompt 1-8 records retained; cache is optimization data and derived certificates/links remain transactionally bound to an existing target PlanVersion |

## Legacy mapping

For an existing `state_events` table, the migration adds `event_key`, scene and
incident placeholders, observed/received timestamps, confidence,
`source_version`, `related_snapshot_id`, `schema_version`, `updated_at`,
provenance, metadata and structured previous/new-state JSON. Legacy rows retain
their original status columns and use those as the read fallback; absent
historical subfields remain absent.
Unavailable history is explicitly represented as `LEGACY`, `legacy`, zero or
NULL. `event_key` is backfilled as `LEGACY_STATE_EVENT_<event_id>` and protected
by a unique index. No historical state is inferred.

## Transaction and rollback policy

`apply_migrations()` checks the migration ledger, starts a transaction, performs
all compatibility changes and table/index/trigger creation, then records a
checksum. Any exception rolls back the transaction. Re-running an applied
migration is a no-op. There are no destructive automatic migrations and no
runtime default database is modified by merely importing the package.

SQLite foreign keys are enabled for every connection. Unique constraints cover
plan versions, snapshot versions, snapshot pairs, dependency bindings,
certificate bindings, cache identity and compiler config/source identity.
Immutable triggers reject updates and deletes for historical records,
including compilation runs/candidates; certificates permit only one-way
revocation. Migration 004 run/change/revocation rows, migration 005
mode-selection rows and migration 006 MARP/repair rows are append-only, and a
duplicate event + PlanVersion + graph + engine/config identity cannot create a
second result.

## Evidence

- `src/fire_agent_demo/runtime/assurance/storage/migrations.py`
- `src/fire_agent_demo/runtime/assurance/storage/database.py`
- `tests/assurance/test_migrations.py`
- `tests/assurance/test_repositories.py`
- `tests/assurance/test_invalidation_persistence.py`
- `tests/assurance/test_mode_selection_persistence.py`
- `tests/assurance/test_marp_persistence.py`
- `tests/assurance/test_reverification_persistence.py`

The offline migration suite verifies empty initialization, repeated migration,
legacy `state_events` preservation, ordered 001-to-007 upgrade, injected
002/003/004/005/006/007 rollback, foreign-key enforcement, immutable
graph/compiler/run/repair history and no data loss. A failed 004/005/006
migration or assurance transaction leaves no partial graph, run, status
change, certificate, repair candidate, PlanVersion, or event.

## Prompt 10 artifact persistence

DAP-Bench artifacts are filesystem release/run records, not production runtime
persistence. Each `artifacts/dap_bench/runs/<run_id>/` is newly created and
contains manifests, predictions, errors, checksums, raw/summary metrics,
statistics, and plane-separated reports. No benchmark command writes the
production assurance database; `allow_persist=false` is validated in the run
configuration.
