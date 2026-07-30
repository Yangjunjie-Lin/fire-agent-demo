# ACTAH Formal Model v1

Status: `PROMPT_4_IMPLEMENTED`. This document freezes the representation and
local structural semantics. It does not define dependency discovery,
invalidation propagation, mode selection, repair or selective re-verification.

## Mathematical object

At assurance time `t`, ACTAH is the finite typed temporal hypergraph

```text
G_t = (V_t, H_t, lambda_V, lambda_H, tau, sigma, alpha, rho, pi, kappa)
```

- `V_t` is the finite set of immutable assurance nodes.
- `H_t` is the finite set of directed hyperedges with non-empty source and
  target sets.
- `lambda_V : V_t -> N` assigns exactly one of the twelve frozen node types.
- `lambda_H : H_t -> R` assigns exactly one of the nine frozen relations.
- `tau` assigns UTC validity intervals, observed/issued/revoked times,
  snapshot identity and source version.
- `sigma : V_t union H_t -> {VALID, INVALID, UNKNOWN, CONFLICTED}` preserves
  the existing authority result without upgrading it.
- `alpha` assigns the closed authority vocabulary; authority is provenance and
  never a substitute for verification.
- `rho` assigns typed provenance back to source Contracts and repositories.
- `pi : H_t -> {AND, OR, NOT, THRESHOLD, NONE}` assigns local logical form.
- `kappa` is the graph completeness record: status, missing categories,
  unresolved references and invariant diagnostics.

The current implementation uses an immutable native Python dataclass backend,
not NetworkX. `ACTAHGraph.add_node` and `add_hyperedge` return new snapshots;
persisted snapshots cannot be updated or deleted.

## Frozen domains

`N` contains exactly Action, PlanStep, SafetyObligation, Rule, Evidence,
DynamicState, Precondition, HumanConfirmation, ResourceVersion,
ReleaseObligation, AssuranceCertificate and Event. Logic groups are
hyperedges, never a thirteenth paper node type.

`R` contains exactly SUPPORTS, REQUIRES, SATISFIES, ENABLES, CONTRADICTS,
BLOCKS, CONFIRMS, INVALIDATES and DEPENDS_ON. The executable compatibility
matrix is `graph/semantics.py:RELATION_COMPATIBILITY`.

## Local logical semantics

- `AND(S,T)`: every member of non-empty `S` is a declared component of the
  same target scope `T`. A production group requires at least two sources.
- `OR(S,T)`: at least two explicitly declared alternatives share target `T`.
- `NOT(S,T)`: an explicit blocker/contradiction must not hold. UNKNOWN is not
  treated as successful negation.
- `THRESHOLD(S,T,q)`: `q` is a typed `ThresholdSpec`; no expression, `eval`,
  callable or natural-language execution is accepted.
- `NONE`: an ordinary declared binary or hyperedge relation with no group.

These semantics validate the representation only. They do not react to a new
event or change another node's status.

## Time and version

Intervals are UTC and half-open: `[valid_from, valid_until)`. A missing bound
is unbounded. Naive timestamps and reversed intervals are rejected. A current
VALID object whose `valid_until <= t` is a validation error. DynamicState must
match the graph snapshot; certificate revocation is preserved as INVALID.
Source version participates in node identity so equal source IDs at different
versions are not merged. Plan and certificate lineage are explicit acyclic
pair sets.

## Authority and provenance

Every node and edge stores a typed `ACTAHProvenance` with source Contract,
record ID, repository/file, source hash, compiler name/version, UTC compile
time, trace/run IDs and related records. Semantic fingerprints exclude local
paths, compile time and trace/run identity but retain the source hash and
compiler version.

Agent Brain may appear only as candidate provenance. A certificate payload
whose issuer is Agent Brain, a VALID certificate over a Safety deny, a HITL
node without HITL authority, or a ReleaseObligation without Final Gate
authority is rejected by the deterministic validator.

## Completeness

`COMPLETE` means the graph faithfully represents all explicit Prompt 3 inputs
provided to the builder and has no unresolved hard object. `PARTIAL` is a
valid noncritical/legacy projection, `INCOMPLETE` preserves critical missing or
UNKNOWN/CONFLICTED/INVALID assurance objects, and `INVALID` records structural
or authority violations. It is not Prompt 5 Critical Dependency Recall.

## Assumptions and exclusions

The builder assumes Prompt 3 already enforced action-catalog and plan-order
normalization. It rechecks catalog scope when IDs are provided. It creates no
PlanDependency and no hidden Rule/Evidence/State. `Event -> INVALIDATES` is
included only when an existing StateEvent explicitly declares `invalidates`.
Prompt 5 automatic compilation, Prompt 6 propagation/revocation, Prompt 7 mode
selection and Prompt 8+ repair/re-verification/benchmark behavior are absent.
