# ACTAH Serialization and Fingerprint v1

## Canonical serialization

`ACTAHNode`, `ACTAHHyperedge`, `ACTAHCompletenessReport` and `ACTAHGraph`
provide deterministic `to_dict`; the graph additionally provides `from_dict`,
`to_json` and `from_json`. JSON uses sorted keys, compact separators, no NaN,
no pickle and no dynamic class loading. Enums are serialized by frozen value
and restored as their declared Enum type. UTC timestamps remain ISO-8601 text.

Unknown non-namespaced fields are rejected. A top-level/node/edge field with
an `x_` prefix is an explicit forward extension and is ignored by v1 readers;
it cannot alter semantic identity. An unsupported core schema version remains
an error. There is no automatic lossy migration of a future graph schema.

## Fingerprint projection

`compute_actah_fingerprint()` hashes canonical JSON over:

- graph/schema version, graph/plan/snapshot scope and source bundle hash;
- catalog scope and plan/certificate lineage;
- typed node identity, status, hard/criticality/confidence, authority,
  temporal interval, source/snapshot version and semantic payload;
- typed hyperedge endpoints, relation, logical group/operator, threshold,
  order semantics, status, authority, time/version and source record IDs;
- graph completeness and diagnostics.

The projection excludes graph `created_at`, provenance compile time,
trace/run ID, local repository path, display label/title/rationale and
non-authoritative metadata. AND/OR/THRESHOLD members and unordered endpoints
are sorted. Ordered predecessor semantics remain ordered. Node and edge
container order never affects the digest.

Tests require same semantic input to match across compile timestamps, and
require status, source version, PlanVersion or logical operator changes to
change the digest.

## Storage migration

Migration `002_actah_graph_snapshots` reuses the Prompt 2 ledger and database.
It creates immutable `actah_graph_snapshots` with graph ID, scene/incident,
plan/version, snapshot FK, graph/schema versions, unique fingerprint, source
bundle hash, completeness, canonical payload and created time. It has no
destructive operation and can upgrade an already-applied `001` store.

`ACTAHGraphSnapshotRepository` verifies JSON deserialization, recomputed
fingerprint and every duplicated scalar column before returning a graph.
Fingerprint/payload corruption raises `ACTAHPersistenceError`. Unique
constraints reject duplicate semantic snapshots, FKs reject orphan plan or
snapshot identities, and triggers reject update/delete. Migration and graph
writes roll back on failure.

## Read-only exports

JSON is the canonical artifact. Mermaid and Graphviz DOT are read-only views;
they include type, status, relation and logical operator and do not hide
INVALID/UNKNOWN/CONFLICTED objects or mutate the graph.
