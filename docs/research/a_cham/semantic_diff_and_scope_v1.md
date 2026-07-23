# Semantic Diff and Scope v1

## Semantic identity

Action identity is the canonical action ID plus parameters, preconditions,
support and predecessor/successor semantics. Step identity includes action
binding, ordinal/order context and semantic inputs; display labels, rationale
and presentation metadata are excluded. Dependency identity includes source
kind, source version, snapshot, status, operator/group and hard/soft role.
Verification context includes policy, resources, verifier/catalog versions,
snapshot compatibility and confirmation scope.

## Change classes

`AssuranceSemanticDiffAnalyzer` classifies unchanged, structural, semantic,
status, version, temporal, new, removed, invalidated and unknown changes for
steps, dependencies, obligations, resources, confirmations, certificates and
graph context. Matching uses semantic projections rather than database IDs;
duplicate action IDs are rejected.

## Closure and scope

`VerificationDependencyClosureAnalyzer` seeds changed graph/dependency objects,
walks ACTAH dependents and plan-step `DEPENDS_ON` edges, then collects affected
actions, steps, obligations, certificates and release obligations. Unknown or
incomplete traversal is a hard stop. The scope classifier creates disjoint
reuse, reverify and full-reverify sets and explicit ESCP/Safety/HITL/Final Gate
flags. A new PlanVersion always reruns the authority stages even when a proof
fragment is eligible for reuse.

## Complexity

Diff is `O(S log S + D log D)` for canonical matching and projection hashing.
Closure is `O(V_c + E_c)` for the reached ACTAH subgraph, plus stable sorting;
reuse decisions are `O(C * 22)` where `C` is candidate certificates. Cache
lookup is indexed by a semantic key. Verification cost is delegated to the
existing authority and is therefore not claimed linear by this package.

## Tests

The semantic suite covers display invariance, parameter/order/version/status/
temporal changes, incomplete closure, same-plan preservation and new-plan
derived IDs. The frozen Gold fixture has 30 cases; the finite model enumerates
61,440 combinations over 1-4 actions, 1-5 dependencies, statuses, snapshots,
ordering, confirmation, certificate state, policy/verifier versions, AND/OR,
and same/new PlanVersion. All critical finite-model comparisons are equal.
