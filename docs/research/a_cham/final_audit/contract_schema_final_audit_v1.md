# Contract, Schema, and Database Final Audit v1

## Canonical uniqueness

All 21 audited contracts have one executable definition: StateSnapshot,
StateDelta, StateEvent, PlanVersion, PlanDependency, AssuranceCertificate,
CertificateDependency, VerificationCacheEntry, AssuranceEvent, ACTAHNode,
ACTAHHyperedge, ACTAHGraph, AssuranceChangeEvent, AssuranceModeDecision,
MARPProblem, MARPSolution, AssuranceRepairResult, AssuranceSemanticDiff,
ReverificationScope, IncrementalVerificationResult, and DAPBenchInstance.
Repository classes in `storage/repositories.py` are persistence adapters, not
duplicate semantic contracts. Compatibility facades re-export/translate and do
not define a second mutable meaning. Duplicate conflicting contract count: 0.

## Versions and persistence

| Layer | Version / migration | Evidence | Status |
| --- | --- | --- | --- |
| Core assurance | `a-cham-runtime-assurance-v1`, migration 001 | state/plan/dependency/certificate/event tables | VERIFIED |
| ACTAH | `ACTAH-v1`, migration 002 | immutable graph snapshots/fingerprints | VERIFIED |
| Dependency compiler | compiler `1.0.0`, migration 003 | candidates/audits/records | VERIFIED |
| Invalidation | engine `1.0.0`, migration 004 | runs/revocations/object changes | VERIFIED |
| Mode selector | selector `1.0.1`, migration 005 | immutable decisions/runs | VERIFIED |
| MARP | exact/scalable `1.0.0`, migration 006 | problems/candidates/solutions/runs | VERIFIED |
| Reverification | executor/reuse/oracle `1.0.0`, migration 007 | diff/scope/cache/results/lineage | VERIFIED |
| DAP-Bench | `dap-bench-v1`, evaluator `1.0.0` | JSON schemas/manifests/checksums | VERIFIED |

SQLite 3.45.3 is the assurance backend. Foreign keys are enabled, stable
identities and unique indexes are present, append-only tables use update/delete
triggers, and multi-record services use transactions. Empty DB, legacy upgrade,
repeat migration, rollback, corruption, duplicate identity, foreign-key, and
repository round-trip tests passed in the 45-test persistence run and the full
suite. Runtime/evaluation stores remain separate.

## Serialization, fingerprint, and integrity

Strict dataclass/Enum JSON uses stable key ordering and rejects unknown core
fields. ACTAH and assurance semantic hashes exclude presentation metadata but
include versions/status/authority; DAP data and release files use SHA-256
manifests. Round-trip and deterministic-order tests passed. No pickle/dynamic
class loading is canonical.

No duplicate `state_events` or certificate table was found. Test-created stores
pass foreign-key and orphan assertions for dependencies, certificates, graph
snapshots, repair runs, derived certificates, and cache references. No orphan
was observed in the audited fixtures. The migration code uses guarded CREATE
statements plus a migration ledger, schema-version checks, column backfill,
constraints, and transactional tests; it is not treated as complete merely
because `CREATE TABLE IF NOT EXISTS` succeeds.

Final status: **VERIFIED** for the tested offline stores. Backward compatibility
is maintained for v1 records; future schemas are rejected rather than silently
lossily converted.

