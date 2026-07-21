# Assurance Dominator Algorithm v1

## Definition

For a critical assurance target `t`, object `d != t` is an Assurance Dominator
when every structurally valid guarantee proof term for `t` contains `d`. The
implementation therefore computes the set intersection of target-focused
assurance proof terms, not a control-flow dominator over PlanStep predecessors.

The domain includes Rule, Evidence, DynamicState, Precondition,
HumanConfirmation, ResourceVersion, SafetyObligation, Action, PlanStep,
ReleaseObligation and AssuranceCertificate nodes. Event and provenance records
are excluded; provenance is not an assurance object.

## Guarantee-path semantics

Path enumeration reuses the independently tested AND/OR semantics documented
for cut analysis. An OR member is not a dominator when another branch bypasses
it. Every necessary AND member can dominate. Stored `DEPENDS_ON` direction is
interpreted as dependent-to-dependency, avoiding the false certificate/release
cycle that would result from generic incoming-edge traversal.

Completed historical PlanSteps are not specially promoted. A node dominates
only if it remains on every current guarantee term. Criticality is inherited
from the target's hard/type semantics, not confidence.

## Algorithm

```text
for each target in canonical order:
    paths = enumerate_guarantee_terms(target)
    dominators = intersection(paths) - {target, Event nodes}
    critical_dominators = dominators if target is critical else empty
    invalidated = critical_dominators with ACTAH status INVALID
```

The output records per-target IDs and scope, exact/bounded method, traversal
count, target subgraph size, completeness, latency, reasons and stable hash.

## Completeness and fail closed

Missing targets, structural incompleteness, path bound or cycle marks the
analysis incomplete. Incomplete analysis does not assert that no dominator
exists and cannot authorize `NO_OP` or ordinary `LOCAL_REPAIR`.
A THRESHOLD edge likewise forces bounded-conservative status because numeric
threshold semantics cannot be proven by static Boolean path intersection.

## Complexity

Given already enumerated path terms, intersection costs
`O(sum(|path|))`. Total complexity includes the potentially exponential AND/OR
path enumeration described in the cut document; it is not equivalent to the
near-linear Lengauer-Tarjan control-flow problem. Memoization bounds repeated
subgraph traversal.

## Recorded result and tests

The frozen fixture analyzed 13 targets, traversed 41 memoized target expansions,
found 28 target/dominator memberships and one invalidated critical dominator,
with complete exact analysis. Tests cover unique/alternative supports,
resource/Action paths, invalidation, Event/provenance exclusion, incomplete
analysis and deterministic output.
