# Invalidation Propagation Algorithm v1

## Interface and result

`InvalidationPropagationEngine.propagate` consumes one admitted
`AssuranceChangeEvent`, the immutable ACTAH snapshot, PlanVersion, canonical
PlanDependencies, certificates, CertificateDependencies, the Prompt 5
completeness report, fixed time and config. It returns one immutable
`InvalidationPropagationResult` with direct changes, logical groups,
obligations, Actions, direct/downstream/unaffected/completed/executing/future
steps, certificate dispositions, release transition, unknown/conflict sets,
trace, fingerprints, visited scope, latency and stable semantic hash.

## Propagation direction

The semantic direction is:

```text
source dependency -> logical support/requirement -> obligation/precondition
-> Action -> PlanStep -> downstream PlanStep -> action certificate
-> plan certificate -> current release eligibility
```

Stored certificate edges retain Prompt 4 direction. Prompt 6 uses
`CertificateDependency` and ACTAH semantic queries rather than reversing or
rewriting stored edges.

## Status and logical semantics

One run is monotone: VALID may degrade to UNKNOWN, CONFLICTED or INVALID;
UNKNOWN/CONFLICTED may degrade to INVALID; INVALID never recovers. A later
recovery requires a new authoritative snapshot and newly issued certificate.

- Hard AND: INVALID dominates, then CONFLICTED, UNKNOWN, VALID.
- OR: any VALID alternative preserves the path; otherwise CONFLICTED, UNKNOWN,
  then all INVALID.
- NOT: explicit active blocker is INVALID; absent is valid only when explicit;
  UNKNOWN and CONFLICTED remain unresolved.
- THRESHOLD: uses frozen `ThresholdSpec`, typed operators, aggregation and unit;
  missing/type/unit ambiguity is UNKNOWN and multi-source conflict is
  CONFLICTED.

## Algorithm

```text
admit event; if rejected, preserve all existing facts and stop
exactly match version/snapshot/field-bound dependencies
degrade matched dependency/node statuses
for each affected logical hyperedge in stable ID order:
    recompute all member statuses
    suppress an invalid OR branch only when another branch is VALID
for every effective path in stable ID order:
    degrade target obligation/Action status
compute direct PlanSteps and breadth-first downstream closure
classify certificates from effective dependency links and Action status
revoke current release eligibility on critical loss, uncertainty or incompleteness
create a new immutable ACTAH snapshot
walk the finite affected graph with a queue and visited sets
sort status changes and emit a deterministic causal trace/hash
```

The implementation uses no recursion. Queue entries are processed once per
node for the frozen run, and all inputs/outputs are sorted before identity or
trace construction. Provenance/conflict cycles therefore terminate.

## Complexity

Index construction and full edge scans make the implemented upper bound
`O(|V| + |E| + |D| + |C| + |L|)`, where `D`, `C` and `L` are dependencies,
certificates and certificate links. The downstream queue itself is
`O(|V_affected| + |E_affected|)`. The current v1 implementation scans ACTAH
edges to find affected groups, so it does not claim a strict sparse-only bound.
The fixed offline run had 29 nodes and 58 edges and visited 5 nodes and 57
edges. Fifty same-input replays measured 15.90595 ms median and 20.067 ms p95
on the audit machine, with one semantic hash. This is reproducibility evidence,
not a general latency claim.

## Determinism and explainability

Equal graph, plan, dependencies, certificates, event, time and config produce
equal affected sets, dispositions, trace and propagation hash. Latency is
excluded from the semantic hash. Every changed object records previous/new
status, trigger, parent causes, logical rule, authority, UTC time and reason
code. Tests freeze repeated-run hash/trace equality, cycle safety, downstream
closure and independent parallel-step preservation.
