# Frozen Scope v1

## Unique research question

Can a safety-bounded planning pipeline maintain action-level assurance under
temporal changes to heterogeneous evidence and operational state, while
invalidating every affected plan soundly, restoring the minimum assurance
needed for a safe decision, and re-verifying only the affected portion without
stale certificate or unsafe release survival?

The question is about assurance maintenance, not autonomous execution and not
general language-model planning.

## Frozen contributions

1. **ACTAH**: Action-Centered Temporal Assurance Hypergraph, a typed temporal
   representation whose action nodes are connected to rule, evidence, state,
   dependency, precondition, contradiction, confirmation, and assurance nodes.
2. **A-CHAM**: Action-Centered Heterogeneous Assurance Maintenance, the
   incremental maintenance algorithm over ACTAH.
3. **Four formal properties**: Sound Invalidation, No Stale Plan Persistence,
   Repair Soundness, and Incremental-Full Equivalence.
4. **DAP-Bench**: Dynamic Assurance Planning benchmark for temporal updates,
   re-planning, safety blocking, and selective verification.

Neither the contribution list nor this document claims that any contribution
is implemented in the current repository.

## Method definition

The frozen method chain is:

```text
ACTAH
 -> Dependency Compilation
 -> Sound Invalidation
 -> Assurance-Aware Mode Selection
 -> Minimum Assurance Restoration
 -> Selective Re-verification
 -> DAP-Bench
 -> Strong Baselines and Formal Evaluation
```

A-CHAM maintains assurance around actions. It does not change the action
catalog, risk authority, Safety authority, HITL authority, or release authority.
ACTAH is a research representation, not a replacement for the runtime
Evidence Registry or Safety Checker.

## Frozen processing modes

Only these four modes are permitted:

```text
NO_OP
LOCAL_REPAIR
GLOBAL_REPLAN
IMMEDIATE_SAFE_BLOCK
```

No fifth mode may be introduced. Mode selection is a future deterministic
component and is not present in the current runtime.

## Fixed benchmark domains

DAP-Bench will be stratified into exactly three assurance-change domains:

1. **Normative/evidence change**: rule, source, evidence, provenance, review,
   contradiction, or freshness changes that alter action support.
2. **Operational state change**: route, sensor, equipment, occupancy, resource,
   event, stale-state, or state-conflict changes.
3. **Safety-obligation and release change**: dependencies, preconditions,
   mandatory/forbidden actions, confirmations, HITL state, certificate
   validity, and release constraints.

Current scenario categories may be used as strata inside these domains, but
they do not create additional domains. The existing
`benchmarks/live_agent_capability_v2` is a development protocol and is not
DAP-Bench.

## In scope

- Versioned temporal assurance records and deterministic contracts.
- Action-centered heterogeneous graph representation.
- Dependency and precondition compilation.
- Sound invalidation and stale-plan prevention.
- Deterministic selection among the four frozen modes.
- Minimum assurance restoration and bounded repair.
- Selective re-verification with an incremental/full oracle.
- DAP-Bench, baselines, formal properties, and artifact reproduction.

## Out of scope

- Real-world execution, actuation, persistence enabled in the online path, or
  field command authority.
- A-CHAM implementation in Prompt 1.
- A second free-decision LLM, a new Agent, model prompt changes, or new API
  integration.
- Changes to action-catalog business content, top-level runtime architecture,
  Safety/HITL/Final Gate authority, or existing runtime outputs.
- Claiming formal proof, deployment readiness, firefighter-expert validity, or
  benchmark credibility before the frozen gates pass.

## No-scope-expansion policy

Every future change must name the prompt, input/output contract, owner module,
and acceptance gate that authorize it. A change that cannot be mapped to this
scope is rejected as `SCOPE_EXPANSION_BLOCKED`. Runtime safety invariants must
remain `real_world_execution_allowed = false` and `allow_persist = false`.
