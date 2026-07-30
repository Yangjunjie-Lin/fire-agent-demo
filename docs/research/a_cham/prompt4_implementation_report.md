# Prompt 4 Implementation Report

## Result

Prompt 4 implements the offline ACTAH representation, deterministic semantic
validator, stable serialization/fingerprint, structural queries and immutable
graph snapshot persistence. It adds no runtime stage and is not called by the
default Pipeline. Prompt 5-10 algorithms remain absent.

## Existing graph audit

| Existing implementation | Purpose/model | Time/logic/authority | Reuse decision | Conflict/ACTAH mapping |
| --- | --- | --- | --- | --- |
| `context/evidence/retrieval/typed_graph.py` | bounded binary evidence graph and ranking | no temporal version or logical hyperedge; attributes are dicts | retain unchanged; reuse source IDs through Prompt 3 | evidence/KG graph, not ACTAH storage |
| `escp/action_support.py:build_action_centered_graph` | single-run Rule/Evidence/State-to-Action proof paths and fingerprint | current snapshot only; partial authority attributes | retain unchanged; Prompt 3 support records are adapter input | useful foundation, not temporal assurance graph |
| `escp/support_paths.py` | typed proof/support record | stale/conflict/provenance fields, not graph lifecycle | consume explicit facts only | no graph merge |
| `candidate_planner.py` Plan ordering | ordered Action dependency list | no general graph Contract | PlanVersion/PlanDependency adapter | ACTAH creates explicit ordered edges |
| `evidence_registry.py` GraphRAG paths | evidence/triple/path registry | evidence domain only | source lineage only | must not become release assurance |
| Resource Admin `GraphService` | resource lineage/query/visualization | separate asset DB and schema | retain separate | control-plane graph, never runtime ACTAH |
| Resource Admin `GraphExporter` | JSON/HTML presentation | no assurance semantics | design reference only | ACTAH exports JSON/Mermaid/DOT separately |
| NetworkX | not present | N/A | not introduced | native immutable typed backend |

No existing graph supplies the twelve-node temporal hypergraph Contract. ACTAH
therefore uses a new representation package but does not rewrite or combine
the Evidence, GraphRAG, plan-order or resource-admin graphs.

## Implemented components

- Closed Enums for 12 nodes, 9 relations, 5 operators, 4 statuses, authority,
  completeness and threshold operators.
- Typed `ACTAHProvenance`, `ACTAHNode`, `ThresholdSpec`, `ACTAHHyperedge`,
  `ACTAHCompletenessReport`, `ACTAHGraph` and validation report.
- Explicit relation compatibility matrix, UTC interval/version functions,
  stable versioned node/edge identities and cycle policy.
- `ACTAHBuilder` plus PlanDependency, certificate, state and event adapters.
  Only existing records are represented; Event invalidation edges require an
  explicit source event field.
- Stable semantic fingerprint, strict JSON round-trip and read-only JSON,
  Mermaid and DOT export.
- Cycle-safe dependency/support/blocker/status/expiry/subgraph queries.
- Migration `002_actah_graph_snapshots` and
  `ACTAHGraphSnapshotRepository` in the Prompt 2 store.
- Offline `scripts/a_cham/build_actah_graph.py` build/validate/persist/read-back
  closure.

## Migration

`002_actah_graph_snapshots` upgrades an empty or existing v1 assurance store.
It is transactional and idempotent, uses PlanVersion/StateSnapshot FKs,
unique graph/fingerprint/source-bundle constraints and immutable triggers.
Tests inject a migration failure, retry the old v1 store, retain Prompt 2
records, reject duplicates/orphans/update/delete and detect payload corruption.

## Offline demonstration

The deterministic Prompt 3 script fixture produced graph
`ACTAH_GRAPH_C675C9C09304AF3A42C213A2`, fingerprint
`28ebcc4ce3fa628318af6855a719f141063a1e9092a83d3407511496703d9b41`,
`COMPLETE`, zero hard UNKNOWN/conflicts/validation errors and
`round_trip_equal=true`. It contains 28 nodes and 57 hyperedges. The fixture
does not require HITL, so HumanConfirmation is absent from this demo; the full
Prompt 3 test fixture builds all twelve node types.

## Test evidence

`pytest -q tests/assurance` passes 147 tests. This includes all node,
relation and operator Contracts, eight formal small cases, a 4x4 status grid,
builder fail-closed cases, identity/authority/temporal/logical/lineage errors,
fingerprint invariance/sensitivity, queries, migration/repository and CLI
idempotency. Ruff and compile checks pass. The complete repository regression
is `1806 passed, 8 skipped, 6 warnings` in 681.59 seconds. Existing decision,
state, evaluation-isolation, architecture/security/integration suites also
passed in their targeted runs. The eight skips are pre-existing artifact-freeze
or Windows symlink/environment skips; no ACTAH test was skipped.

The offline CLI was run twice against the same SQLite database. Both runs
returned graph `ACTAH_GRAPH_C675C9C09304AF3A42C213A2`, fingerprint
`28ebcc4ce3fa628318af6855a719f141063a1e9092a83d3407511496703d9b41`,
`round_trip_equal=true`, and zero validation errors.

## Safety and compatibility

`real_world_execution_allowed=false` is a graph invariant. The local store is
explicit while runtime `allow_persist=false` is unchanged. The package imports
no model transport, creates no Action outside PlanVersion, cannot issue or
upgrade certificates and does not alter ESCP, Safety, HITL, Composer or Final
Gate outputs. Existing Prompt 1-3 APIs and migration 001 remain compatible.

## Known limitations and Prompt 5 entry

ACTAH represents the explicit Prompt 3 dependency set. It does not discover
implicit/transitive dependencies or establish Critical Dependency Recall.
Completeness is representation completeness, not a formal A-CHAM guarantee.
Prompt 5 may consume the frozen node/relation/operator/validator Contracts to
implement the separately tested automatic Dependency Compiler; it must not
modify the canonical graph vocabulary or add invalidation behavior.
