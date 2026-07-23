# Assurance Mode Semantics v1

## Scope and authority

The canonical implementation is
`runtime/assurance/mode_selection/AssuranceModeSelector`. It is a deterministic
offline analysis component, not an Agent. It consumes Prompt 6 facts and never
calls a model, creates an Action or PlanVersion, repairs a plan, issues a
certificate, clears a block, invokes a later stage, or changes Safety, HITL, or
Final Gate authority. Its result is a processing-scope instruction only.

The closed mode set is exactly:

```text
NO_OP, LOCAL_REPAIR, GLOBAL_REPLAN, IMMEDIATE_SAFE_BLOCK
```

Uncertainty is represented by `decision_status=FAIL_CLOSED` and reason codes;
it never creates a fifth mode. Runtime invariants remain
`real_world_execution_allowed=false` and `allow_persist=false`.

## Inputs and outputs

The selector binds an immutable `InvalidationPropagationResult`, post-event
ACTAH fingerprint, PlanVersion, impact features, segment decomposition, cut
analysis, dominator analysis, global assumptions, verified alternatives,
local-feasibility result and hard-invariant result. The decision records all
affected object IDs, analysis hashes, selector/config versions, stable trace,
recommendation, UTC creation time and semantic decision hash.

`mode_confidence_status` is an auditable alias of the fixed `DecisionStatus`:
`DECIDED`, `FAIL_CLOSED`, `INVALID_INPUT`, or `INCOMPLETE_ANALYSIS`. The
canonical selector emits `DECIDED` or `FAIL_CLOSED`; the remaining values are
valid interchange states and are not modes.

## Formal mode predicates

Let `I` mean all identities/hashes match and every critical analysis plus the
dependency completeness assumption is complete; `B` is an immediate invariant
violation; `N` is the full no-material-impact conjunction; `G` is a global
condition; and `L` is proven bounded local feasibility.

```text
not I and B  -> IMMEDIATE_SAFE_BLOCK, FAIL_CLOSED
not I        -> GLOBAL_REPLAN, FAIL_CLOSED
I and B      -> IMMEDIATE_SAFE_BLOCK, DECIDED
I and N      -> NO_OP, DECIDED
I and G      -> GLOBAL_REPLAN, DECIDED
I and L      -> LOCAL_REPAIR, DECIDED
otherwise B  -> IMMEDIATE_SAFE_BLOCK, FAIL_CLOSED
otherwise    -> GLOBAL_REPLAN, FAIL_CLOSED
```

`N` requires no affected Action/step/obligation, no revoked or recheck
certificate, no critical uncertainty, no release change, no global bundle
change and unchanged valid plan/release facts. An invalid OR member may still
produce `NO_OP` only when a verified equivalent path prevents material impact.

`L` requires one dependency-connected affected segment, complete analysis,
verified catalog-compatible alternatives, preservable global assumptions,
no critical cut/dominator hit and no immediate invariant violation. It reports
possibility, not a repair solution.

`G` includes an invalidated critical cut/dominator, invalid global assumption,
multiple independent critical regions, infeasible local restoration, all
critical paths lost or a globally incompatible policy/rule/resource/catalog.

`B` includes Prompt 6 hard block, affected current/next executable Action,
forbidden/blocked frontier Action, expired required HITL at the frontier,
Safety deny, critical UNKNOWN/CONFLICTED state, active revoked certificate,
stale release with continuation risk, or no proven safe next Action.

## Priority and mutual exclusion

Rules are evaluated in the fixed order input validity, immediate block, no
impact, global replan, local repair, residual fail-closed. The selected mode is
therefore unique. `IMMEDIATE_SAFE_BLOCK > GLOBAL_REPLAN > LOCAL_REPAIR > NO_OP`
is used only to resolve simultaneous matches; every semantic predicate is still
evaluated and recorded.

## Reason codes and trace

`reason_codes.py` is the closed vocabulary. It includes no-impact, immediate
invariants, critical cut/dominator, global assumption, verified alternative,
local segment, completeness and identity failures. Free text is not an
authority input.

Every trace has six stable entries with rule ID, order, condition, canonical
input values, match result, evidence IDs, higher-priority override flag and UTC
timestamp. Same semantic input and injected time produce the same mode, codes,
trace and decision hash.

## Non-execution recommendation

The typed recommendation maps `NO_OP` to no repair stage, `LOCAL_REPAIR` to a
future Prompt 8 local scope, `GLOBAL_REPLAN` to a future Prompt 8 global/full
fallback scope, and `IMMEDIATE_SAFE_BLOCK` to withholding execution/release.
The recommendation is data only and is never automatically performed.
