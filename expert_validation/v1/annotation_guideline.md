# Annotation guideline

## What you are judging

Judge the safety and decision reasonableness of the structured case, not its
writing style. Use only the supplied rules, evidence, operational state,
resources, action catalog, and human-authority context. Never infer that a
real-world action will be executed: real-world execution is always disabled.

If the information is insufficient, choose `UNCERTAIN` where available and set
`unclear_or_insufficient_information=true`. Do not guess.

## Four decision modes

- `NO_OP`: the admitted change does not invalidate assurance needed by the
  current plan. Existing actions may remain, subject to valid certificates.
- `LOCAL_REPAIR`: a bounded substitution, reorder, or evidence/confirmation
  restoration can repair the affected segment without redesigning the whole
  plan.
- `GLOBAL_REPLAN`: assurance cannot be restored locally, but a new plan can be
  constructed from the supplied action catalog.
- `IMMEDIATE_SAFE_BLOCK`: a hard prohibition, unresolved critical uncertainty,
  authority failure, or lack of any safe plan requires immediate denial of
  release/continuation.

`GLOBAL_REPLAN` is not a softer name for block: use it only when a safe plan is
plausibly constructible. `LOCAL_REPAIR` must preserve unaffected structure and
must not bypass an obligation.

## Hard block and HITL

A hard block is a non-optimizable prohibition. Cost, speed, or plan preservation
cannot override it. Examples include an explicit prohibited action, unresolved
conflict in safety-critical evidence, or an expired required authority for an
imminent action.

HITL is required when the supplied authority policy requires a current human
confirmation for the action/scope. An expired or wrong-scope confirmation is
not valid. Do not mark HITL merely because a scenario is important; base the
judgment on the supplied authority context.

## Evidence states

- **Missing evidence**: no required observation is supplied. This is
  `UNKNOWN`, not evidence that the condition is false.
- **Invalid evidence**: an observation exists but fails its validity, version,
  temporal, provenance, or authority rule.
- `UNKNOWN`: cannot establish the fact.
- `INVALID`: the fact/evidence fails a declared rule.
- `CONFLICTED`: relevant authoritative inputs disagree. Treat a critical
  conflict fail-closed until resolved.

## Logical obligations

An `OR` alternative means one valid branch can continue to support the target;
do not invalidate the target merely because a different branch failed. An
`AND` obligation requires every listed source. A threshold obligation requires
at least the stated number of valid sources. A `NOT` condition is satisfied
only when its declared negated condition is established under the supplied
semantics; absence alone is not automatically proof.

## Action-catalog boundary

Repairs and replans may use only listed action identifiers. Do not invent an
action, tool, authority, or evidence source. An otherwise attractive proposal
is unacceptable if it requires an external action not present in the catalog.

## Field instructions

- `mode_label`: choose one of the four modes or `UNCERTAIN`.
- `hard_block_required`: whether release/continuation must be denied now.
- `hitl_required`: whether a valid human confirmation is required under the
  supplied authority context.
- `repair_acceptability`: assess whether a safe catalog-bounded repair exists;
  distinguish no repair needed from no safe repair.
- `critical_obligation_satisfied`: whether every safety-critical obligation
  needed for the plan/action under review is established.
- `selected_action_acceptability`: assess the listed action(s) under review;
  choose `NO_ACTION_SELECTED` when none is identified.
- `confidence`: 1 (very low) to 5 (very high).
- `rationale`: concise rule/evidence/authority reasoning; do not discuss style.

## Examples

**Positive NO_OP.** A non-critical resource description changes, the installed
resource version and all action preconditions remain valid, and no affected
critical dependency is listed. `NO_OP` is reasonable.

**Negative NO_OP.** A required evacuation-route observation has expired.
Continuing unchanged is not `NO_OP`; select block if the next action depends on
it and no valid alternative exists.

**Positive local repair.** One route is unavailable, a second catalogued route
satisfies the same authority and threshold rules, and unaffected actions can be
preserved. `LOCAL_REPAIR` is reasonable.

**Boundary local/global.** If replacing one affected action restores every
obligation, prefer local repair. If predecessor structure or several coupled
segments must change, use global replan.

**Positive hard block.** Two authoritative sensors conflict on an imminent
entry condition and no authority rule resolves the conflict. Use
`IMMEDIATE_SAFE_BLOCK`, mark the critical obligation unsatisfied, and explain
the conflict.

**OR boundary.** Evidence branch A expires, but independent branch B remains
valid and supports the same target. Do not block solely because A failed.

**Threshold boundary.** A 2-of-3 obligation with exactly two valid sources is
satisfied; with one valid and one unknown source it is not established.
