# Dependency Completeness Semantics v1

## Claim boundary

Prompt 5 completeness means coverage of the frozen, independently enumerable
structured obligations available to the compiler. It is not a proof that all
real-world causal dependencies have been observed, and it is not Sound
Invalidation. The report therefore carries the explicit Boolean
`dependency_completeness_assumption_satisfied` rather than an unconditional
world-completeness claim.

## Independent expected set

`expectations.py:build_expected_dependencies` derives expected semantic keys
directly from:

- selected plan steps and explicit predecessor/dependency references;
- catalog preconditions, mandatory, forbidden and blocked actions;
- explicit rule, evidence and state action bindings;
- required HITL confirmations and available receipts;
- versioned resources and authority artifacts;
- the existing versioned release policy.

It does not import or inspect extractor results. Gold evaluation labels are
stored separately in hand-authored JSON and are loaded without importing the
compiler.

The semantic key includes plan step, action, dependency type/source/version,
relation, logical group/operator, snapshot and validity interval. A relation at
a different version or snapshot does not satisfy the expectation.

## Status calculation

| Status | Exact meaning |
| --- | --- |
| `COMPLETE` | no expected dependency is missing, no critical matched dependency is unresolved, no rejected candidate affects completeness, and the ACTAH input is valid |
| `PARTIAL` | expected dependencies are covered but at least one non-required candidate was rejected; no unsafe completeness claim is made about it |
| `INCOMPLETE` | expected dependency, critical dependency, hard blocker, or resolved critical support is missing |
| `INVALID` | ACTAH/schema validation fails or the compilation cannot form a legal typed result |

`UNKNOWN` and `CONFLICTED` critical candidates count as unresolved even when the
relationship is present. A stale state therefore cannot satisfy the
completeness assumption merely because its ID was compiled.

## Critical and hard-blocker rules

Critical expectations include hard catalog preconditions, mandatory and
release obligations, blockers, required confirmations, and dependencies marked
hard by their structured authority source. Hard blockers are explicit
`BLOCKS`/`CONTRADICTS` relations whose absence could remove a deny. Confidence
does not reduce their criticality.

The report records expected, compiled and missing IDs separately for critical
dependencies and hard blockers. It also records per-action, per-plan-step and
per-release-obligation Booleans. Missing critical or blocker IDs make the
assumption false and force certificates to be non-releasable through the
existing Prompt 3 certificate compiler.

## Hash and audit semantics

The completeness report hash covers all semantic fields except the hash itself.
The compilation hash additionally binds plan hash, compiler config, source
bundle hash, candidate lifecycle/statuses, canonical dependency hashes and the
completeness hash. The audit manifest binds extractor versions/counts,
validation errors, type/relation/group/status/criticality counts and missing
critical/blocker IDs.

## Known limits

- There is no transitive dependency closure in Prompt 5.
- Implicit domain causality absent from all structured sources is outside the
  completeness assumption and must be exposed through curated/expert gold.
- No event propagation or certificate revocation occurs.
- The FIRE_CURATED set is an internal curated test set, not DAP-Bench and not
  independent expert validation.
- `COMPLETE` is scoped to one immutable plan/snapshot/source-bundle identity.
  It makes no cross-time persistence claim.
