# ACTAH Semantic Validation v1

`validate_actah_graph()` is deterministic and non-mutating. It returns a typed
report; it never repairs status, inserts nodes/edges, chooses an authority, or
propagates an event.

## Invariant classes

| Category | Checks | Fail-closed result |
| --- | --- | --- |
| Identity | stable node/edge ID, unique canonical source identity, endpoint existence, Action/PlanStep binding, catalog scope | error; graph cannot be COMPLETE |
| Type | relation compatibility, certificate dependency direction, ReleaseObligation direction | error |
| Temporal | aware UTC, ordered intervals, snapshot equality, expired VALID, revoked VALID | error |
| Authority | no Agent Brain issuer, no Safety deny override, HITL source, Final Gate release source/reference | error |
| Logical | operator/relation compatibility, group size/scope, threshold schema, unmarked conflicting duplicate | error |
| Lineage | node/graph plan scope, certificate plan binding, plan/certificate lineage acyclicity | error |
| Completeness | hard non-VALID objects and Prompt 3 compilation status cannot coexist with COMPLETE | error |

## Cycle policy

The PlanStep predecessor graph, Action execution dependency graph,
PlanVersion parent lineage and certificate reissue lineage are checked with a
finite Kahn traversal and must be acyclic. Evidence/rule contradictions and
provenance references may cycle; queries use visited sets and bounded depth.
No recursive invalidation traversal exists in Prompt 4.

## Error code catalog

| Code | Meaning |
| --- | --- |
| `IDENTITY_NODE_ID_MISMATCH` | node ID differs from typed source/version identity |
| `IDENTITY_EDGE_ID_MISMATCH` | hyperedge ID differs from canonical members/relation/group |
| `IDENTITY_SOURCE_MAPPING_CONFLICT` | equal typed source/version maps to multiple nodes |
| `IDENTITY_EDGE_ENDPOINT_MISSING` | edge references an absent node |
| `IDENTITY_ORPHAN_PLAN_STEP` | PlanStep lacks its Action |
| `SCOPE_SCENE_INCIDENT_MISMATCH` | node scene/incident differs from graph |
| `SCOPE_PLAN_VERSION_MISMATCH` | node plan/version differs from graph |
| `TYPE_RELATION_INCOMPATIBLE` | source/relation/target triple not in frozen matrix |
| `TEMPORAL_SNAPSHOT_MISMATCH` | DynamicState is not bound to graph snapshot |
| `TEMPORAL_VALID_EXPIRED` | expired object is marked VALID |
| `TEMPORAL_REVOKED_CERTIFICATE_VALID` | revoked certificate is marked VALID |
| `AUTH_AGENT_BRAIN_CERTIFICATE` | Agent Brain is represented as certificate issuer |
| `AUTH_SAFETY_DENY_OVERRIDDEN` | VALID certificate conflicts with explicit Safety deny |
| `AUTH_HITL_SOURCE_INVALID` | confirmation lacks HITL authority |
| `AUTH_RELEASE_SOURCE_INVALID` | release obligation lacks Final Gate authority |
| `AUTH_RELEASE_WITHOUT_FINAL_GATE` | eligible certificate lacks released Final Gate reference |
| `LOGICAL_GROUP_SCOPE_MISMATCH` | group crosses target/operator/relation scope |
| `LOGICAL_GROUP_TOO_SMALL` | AND/OR group has fewer than two sources |
| `LOGICAL_CONFLICT_UNMARKED` | same semantic edge has incompatible statuses without CONFLICTED |
| `LINEAGE_CROSS_VERSION_EDGE` | edge crosses PlanVersion without permission |
| `LINEAGE_CERTIFICATE_PLAN_MISMATCH` | certificate belongs to another PlanVersion |
| `CYCLE_PLAN_STEP_PREDECESSOR` | execution ordering cycle |
| `CYCLE_ACTION_DEPENDENCY` | Action dependency cycle |
| `CYCLE_PLAN_VERSION_LINEAGE` | plan parent cycle |
| `CYCLE_CERTIFICATE_LINEAGE` | certificate reissue cycle |
| `COMPLETENESS_HARD_UNRESOLVED` | COMPLETE graph contains a hard non-VALID object |
| `COMPLETENESS_DEPENDENCY_STATUS` | Prompt 3 compilation status forbids COMPLETE |
| `COMPLETENESS_GRAPH_DECLARED_INVALID` | builder already identified structural invalidity |

## Local semantic cases

Tests freeze Rule-to-Action, heterogeneous AND, evidence OR, NOT blocker,
typed threshold, multi-level assurance, hard UNKNOWN and CONFLICTED evidence.
An exhaustive 4x4 node/edge status grid confirms the representation never
upgrades UNKNOWN or CONFLICTED. These are structural/local semantics, not a
proof of Sound Invalidation or Incremental-Full Equivalence.
