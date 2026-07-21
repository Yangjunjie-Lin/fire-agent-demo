# Deterministic Dependency Compiler Design v1

## Scope and authority

The canonical implementation is
`src/fire_agent_demo/runtime/assurance/dependency/DependencyCompiler`. It is an
offline, deterministic compiler from already-produced runtime facts to typed
`PlanDependency` records. It has no action-selection, safety-approval, HITL,
certificate-issuance, release, invalidation, mode-selection, or repair
authority. It does not call an LLM and cannot add an action to the catalog.

The compiler may preserve `VALID`, `INVALID`, `UNKNOWN`, or `CONFLICTED` source
status. It may reject malformed candidates or require review. It may never
promote a non-authoritative, stale, conflicting, or missing fact into valid
safety support. Confidence is evidence metadata and never resolves an
authority conflict.

## Canonical pipeline

```text
NormalizedAssuranceRuntimeResult + PlanVersion + StateSnapshot
        + versioned DependencySourceBundle
  -> 10 deterministic extractors
  -> DependencyCandidate(EXTRACTED)
  -> catalog/step/alias normalization
  -> version-, snapshot-, time-, scope-sensitive deduplication
  -> deterministic criticality classification
  -> relation, authority, temporal and threshold validation
  -> explicit AND/OR/NOT/THRESHOLD group compilation
  -> canonical PlanDependency records
  -> independently constructed expected dependency set
  -> DependencyCompletenessReport
  -> DependencyCompilationAuditManifest
```

`compiler.py:DependencyCompiler.compile` is the only canonical compilation
entry. `adapters/dependency_adapter.py` remains the Prompt 3 explicit mapping
adapter and is consumed as an extractor source; it is not a competing Prompt 5
compiler.

## Candidate lifecycle

`DependencyCandidate` uses the closed lifecycle:

- `EXTRACTED`: structured source record projected by an extractor.
- `NORMALIZED`: action aliases and step scope resolved deterministically.
- `VALIDATED`: schema, relation, authority and temporal checks passed.
- `REQUIRES_REVIEW`: preserved but not valid support; fail-closed.
- `CONFLICTED`: incompatible source facts preserved together.
- `REJECTED`: illegal schema, catalog, scope, relation or group; excluded from
  canonical dependencies.

Candidate identity includes plan/step/action scope, type/relation/group,
source version, snapshot, validity interval, authority, source hash and
extractor version. Lifecycle status is excluded, so validation does not change
identity. JSON read-back canonicalizes tuple fields.

## Normalization and deduplication

`normalization.py` accepts only canonical catalog IDs or explicit aliases.
Unknown actions, missing source IDs, unknown steps, action/step mismatch and
ambiguous repeated-action scope are rejected. No new action is created.

`deduplication.py` removes only exact semantic duplicates. Different source
versions, snapshots, validity intervals, plan steps, relations, authority, or
source hashes remain distinct. Same-scope support/block, valid/invalid,
hardness, group or same-authority content conflicts become `CONFLICTED`; the
compiler does not choose a winner.

## Validation

`validation.py` reuses the Prompt 4 ACTAH compatibility matrices. It validates:

- source/target node types and relation;
- logical operator compatibility and typed threshold specification;
- source classification and dependency-specific authority allowlists;
- plan snapshot binding, UTC validity interval and stale state;
- version presence for critical rule/evidence/state/confirmation/resource;
- support confidence threshold without treating retrieval as entailment.

Agent Brain material is `CANDIDATE_ONLY` and cannot become authoritative
support. Missing or expired critical facts become `UNKNOWN`/`INVALID` and
`REQUIRES_REVIEW`, never a release approval.

## Logical groups

`grouping.py` compiles only explicit groups. AND/OR groups require at least two
members; NOT represents an explicit blocker; THRESHOLD requires one valid,
identical `ThresholdSpec` for all members. Group scope must share the same
action and plan step. Group IDs hash normalized member semantics and source
versions. No Boolean propagation is executed in Prompt 5.

## Criticality and completeness

`criticality.py` derives criticality from hard flags, release obligations,
blockers and confirmations using fixed rules. It does not use confidence as a
safety override.

`expectations.py` constructs the expected set independently from structured
catalog obligations, plan structure, registries, HITL requirements, resource
versions and existing release policy. It does not consume extractor output.
`completeness.py` compares semantic keys and reports per-action, per-step,
per-obligation, critical and hard-blocker coverage. The completeness assumption
is true only when every expected critical dependency and blocker is present,
all matched critical dependencies are resolved, and ACTAH validation succeeds.

## Persistence closure

`DependencyCompilationService.compile_and_persist` executes the Prompt 3
normalization, compiler, deterministic certificate re-compilation, ACTAH build,
audit event creation and persistence in one SQLite transaction. The caller must
invoke it explicitly; there is no default runtime hook. Stable input/config
identity makes retries return `already_exists=true`. Any plan, dependency,
certificate/link, graph or audit write failure rolls back the closure.

Migration `003_dependency_compiler_audit` stores immutable compilation records
and complete candidate payloads. Runtime and evaluation databases remain
caller-selected and separate. `allow_persist=false` and
`real_world_execution_allowed=false` remain unchanged runtime invariants; this
explicit local artifact store performs no real-world or external persistence.

## Deferred behavior

Prompt 5 does not implement transitive closure, invalidation propagation,
certificate auto-revocation, assurance cut sets, dominators, the four-mode
selector, MARP, cache reuse, selective re-verification, or DAP-Bench. These are
respectively owned by Prompts 6-10.
