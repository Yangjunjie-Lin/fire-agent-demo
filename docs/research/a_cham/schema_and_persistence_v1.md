# A-CHAM Schema and Persistence v1

Status: `PROMPT_2_IMPLEMENTED`, with temporal algorithms intentionally deferred.
This document describes an explicit offline research database. Importing or
opening it is opt-in and does not change the existing pipeline's
`allow_persist=false` behavior or permit external side effects.

## Canonical relationship

```text
dynamic_entities/latest_states/state_events (legacy-compatible base)
        |
        +--> state_snapshots -- state_deltas
        |
        +--> plan_versions -- plan_dependencies
                              |
                              +--> assurance_certificates
                                      |
                                      +--> certificate_dependencies
                                      +--> verification_cache_entries

assurance_events audit the lifecycle without executing any policy.

actah_graph_snapshots stores immutable Prompt 4 semantic graph snapshots.
```

`state_events` is the existing runtime table. Migration
`001_a_cham_method_enablement` adds nullable compatibility columns and a unique
`event_key`; it does not create a second event table. Existing rows are retained
and are mapped with a `LEGACY_STATE_EVENT_<integer>` key, `LEGACY`
scene/incident, zero confidence and `legacy` source version where those values
did not exist.

## Contract-to-table mapping

| Contract | Table | Identity and versioning | Immutable policy |
| --- | --- | --- | --- |
| `StateSnapshot` | `state_snapshots` | `snapshot_id`, unique scene/incident/version, deterministic `snapshot_hash` | no update/delete |
| `StateDelta` | `state_deltas` | `delta_id`, unique from/to snapshot pair, deterministic `delta_hash` | no update/delete |
| `StateEvent` | existing `state_events` | `event_key` plus legacy integer key | legacy rows preserved; new records append |
| `PlanVersion` | `plan_versions` | `plan_id` plus unique `version_number`, `plan_version_id`, parent lineage, `plan_hash` | no update/delete |
| `PlanDependency` | `plan_dependencies` | `dependency_id`, explicit relation/source uniqueness per version | no update/delete; status is recorded only |
| `AssuranceCertificate` | `assurance_certificates` | `certificate_id`, plan-version binding, issuance hash | immutable except one-way revocation |
| `CertificateDependency` | `certificate_dependencies` | certificate/dependency pair and issue-time hash | no update/delete |
| `VerificationCacheEntry` | `verification_cache_entries` | verifier/policy/resource/dependency identity | no automatic reuse |
| `AssuranceEvent` | `assurance_events` | `assurance_event_id` | no update/delete |
| `ACTAHGraph` | `actah_graph_snapshots` | stable graph ID, unique semantic fingerprint and source bundle | no update/delete |

JSON columns are canonical JSON (sorted keys, compact separators, no NaN), not
an untyped substitute for authority fields. All contracts carry a schema
version, UTC ISO-8601 timestamps, source, provenance and auxiliary metadata.

## Authority and lifecycle rules

- The adapter reads explicit ESCP, state and deterministic verifier fields only.
- Agent Brain never creates a certificate, dependency approval or release status.
- `real_world_execution_allowed` is database-constrained to false in plan and
  certificate records.
- A plan revision is a new `PlanVersion`; an old version cannot be overwritten.
- A certificate is bound to a `plan_version_id`, not only to `plan_id`.
- Revocation is a one-way transition and retains the issuance hash; a new
  verification requires a new certificate row.
- `AssuranceEvent` records lifecycle facts but does not propagate invalidation.
- Snapshots and deltas are structural records. No safety impact, dependency
  closure, mode selection or repair is computed here.

## Runtime/evaluation isolation

`connect_assurance_database(path)` is the only new persistence entry point and
requires an explicit local path. The normal orchestrator, evaluation judge and
external DeepEval plane do not call it. The existing dynamic-state and
resource-admin stores remain separate; no evaluation result is inserted into a
runtime decision store. `allow_persist=false` continues to mean no real-world
or external production persistence, while this local database stores
reproducible internal research records.

## Deferred semantics

Automatic/transitive dependency compilation, cross-time logical propagation, sound
invalidation, assurance cut sets, mode selection, MARP, cache reuse, selective
verification and DAP-Bench remain later Prompt 5+ work. Current `current_status` and
`propagation_policy` fields are validated storage values only.
