# Minimum Assurance Restoration Problem v1

## Scope

MARP is the deterministic candidate-plan problem solved after Prompt 7 has
selected one of `NO_OP`, `LOCAL_REPAIR`, `GLOBAL_REPLAN`, or
`IMMEDIATE_SAFE_BLOCK`. It does not select the mode, approve safety, confirm a
human decision, release a plan, or execute an action.

The canonical input is `MARPProblem`. Its semantic identity binds the original
PlanVersion, invalidation event/run, ModeDecision, ACTAH fingerprint,
Dependency Compiler hash, current snapshot, Action Catalog, hard obligations,
scope, cost configuration, and compilation time. A cross-version plan
reference is a compilation error. A missing or mismatched required snapshot or
an incomplete dependency assumption produces `INCOMPLETE` and fails closed.

## Sets and decision variables

Let `S` be original steps, `A` catalog actions, `P` candidate positions, `F`
frozen steps, `M` mutable steps, `B` blocked/forbidden actions, and `O_h` hard
assurance obligations. The exact model exposes auditable equivalents of:

```text
x[a,p]       action a occupies position p
keep[s]      original step s remains
delete[s]    original position s is empty
replace[s,a] position s is occupied by a different action
order[i,j]   i precedes j
use[e]       new evidence acquisition is required
refresh[q]   state refresh is required
hitl[h]      new confirmation is required
verify[v]    re-verification scope is incurred
```

## Feasibility

A candidate is structurally feasible only if all applicable constraints hold:

1. every action is catalog-bound and occurs at most once;
2. mandatory actions and hard obligation alternatives are present;
3. forbidden, blocked, invalidated, and catalog-disallowed actions are absent;
4. hard preconditions and ordering/dependency constraints hold;
5. invalid state, evidence, confirmation, or resource facts are rejected;
6. unknown refresh/acquisition/HITL facts remain explicit pending work;
7. `LOCAL_REPAIR` preserves every frozen position and plan length;
8. completed steps are immutable in local and global modes;
9. an incomplete problem cannot yield a repair candidate;
10. release remains outside the solver and requires the full existing gates.

`MARPConstraintCompiler` is the single typed compiler/checker for these facts.
The CP-SAT model encodes structural constraints, then the same compiler checks
the materialized plan before it can enter verification.

## Optimization and result

Among feasible candidates, MARP minimizes the frozen eight-component integer
cost from `marp_cost_model_v1.md`. Equal-cost solutions prefer more retained
old actions and then canonical action/position order. A `MARPSolution` records
the candidate, edits, pending acquisition/refresh/HITL work, verification
scope, hard-constraint result, full cost decomposition, solver configuration,
status, and stable semantic hash.

`OPTIMAL` means the exact CP-SAT primary objective was proven optimal.
`FEASIBLE` is not release approval. `TIME_LIMIT`, `UNKNOWN`, `INFEASIBLE`, and
`INVALID_PROBLEM` cannot create a PlanVersion. `BLOCK_ONLY` contains no plan.
`NO_REPAIR_REQUIRED` still passes the full verification pipeline.

## Claim boundary

The executable claim is finite and conditional on the frozen structured
Dependency Completeness Assumption. It is not a machine-checked proof and does
not cover hidden real-world causality. Every contract fixes
`real_world_execution_allowed=false`; `MARPProblem.allow_persist=false` means
only the lifecycle service may persist an accepted result.
