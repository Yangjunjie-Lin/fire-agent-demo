# Local Repair Feasibility v1

## Boundary

`LocalRepairFeasibilityAnalyzer` reports whether a bounded local restoration
space is structurally possible. It does not generate, reorder, remove or add an
Action; solve MARP; create a PlanVersion; issue a certificate; or invoke Prompt
8. `FEASIBLE` is not a guarantee that Prompt 8 will find a solution.

## Segment definition

PlanStep vertices use explicit `predecessor_step_ids` and
`dependency_step_ids`. A segment is a weakly connected component of affected
vertices in that dependency graph. Adjacent ordinals on independent branches
remain separate. Each stable segment records ordered members, entry/exit
dependencies, unaffected ancestors, affected descendants, independent parallel
steps and affected critical obligations. Missing references or a cycle makes
segment analysis incomplete.

## Prefix and suffix preservation

For one segment, the preservable prefix is every unaffected step before the
minimum segment ordinal and the preservable suffix is every unaffected step
after the maximum segment ordinal. This is an analysis fact only. Prompt 8 must
re-validate ordering and all hard obligations before using either set.

## Verified alternatives

Alternatives come only from explicit valid ACTAH OR branches or caller-supplied
records that are `VALID`, already verified, PlanVersion-compatible and, for an
Action, present in the existing catalog. UNKNOWN, CONFLICTED, INVALID,
unverified, cross-version or Agent Brain/LLM-generated candidates are excluded.

## Status predicates

`FEASIBLE` requires all critical analyses and completeness assumptions, exactly
one affected segment, no immediate invariant, no critical cut/dominator hit,
no invalid/uncertain global assumption and at least one valid alternative
support or Action.

`INFEASIBLE` follows from an immediate invariant, critical cut/dominator,
invalid global assumption, multiple independent segments, no valid alternative
or a non-restorable hard obligation. `UNKNOWN` follows from missing scope,
incomplete dependency/cut/dominator/alternative analysis or uncertain global
assumption. `CONFLICTED` is retained as a valid interchange status. Neither
UNKNOWN nor CONFLICTED can select `LOCAL_REPAIR`.

The result includes candidate IDs, preservable prefix/suffix, obligations to
restore, required state/evidence/HITL refreshes, global constraint verdict,
blocking reason codes and a stable analysis hash.

## Recorded result and tests

The fixed Rule supersession affects one segment but its next executable Action
is INVALID, a critical cut/dominator is lost and no verified alternative exists;
local feasibility is therefore `INFEASIBLE` with `NEXT_ACTION_UNSAFE`. Tests
cover substitution, no alternative, prefix/suffix, multiple segments, global
loss, incomplete/unknown analysis, invalid alternatives and model-candidate
exclusion.
