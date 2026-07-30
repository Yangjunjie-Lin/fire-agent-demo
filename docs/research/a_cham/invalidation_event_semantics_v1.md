# Invalidation Event Semantics v1

## Canonical contract

`AssuranceChangeEvent` in `runtime/assurance/invalidation/contracts.py` is the
only Prompt 6 change-event Contract. Existing `StateEvent` records enter through
`change_event_from_state_event`; Prompt 6 does not create a second state-event
store. Identity is a SHA-256 projection over scope, subject, versions, statuses,
times, authority and payload. All times are aware UTC, the Contract is frozen,
and payload text cannot execute a condition.

## Frozen event types

| Event | Subject | Required authority | Direct status |
| --- | --- | --- | --- |
| `STATE_CHANGED` | DynamicState | state source/authority | explicit deterministic `new_status`, otherwise UNKNOWN |
| `STATE_EXPIRED` | DynamicState | state source/temporal authority | UNKNOWN |
| `SENSOR_CONFLICT` | DynamicState | state source/authority | CONFLICTED |
| `EVIDENCE_CONTRADICTED` | Evidence | evidence authority | explicit INVALID or CONFLICTED |
| `RULE_SUPERSEDED` | Rule | rule authority/registry | INVALID |
| `CONFIRMATION_EXPIRED` | HumanConfirmation | HITL authority | INVALID |
| `RESOURCE_VERSION_CHANGED` | ResourceVersion | resource/system authority | UNKNOWN pending compatibility verification |
| `HARD_BLOCK_ACTIVATED` | Rule, state, obligation or blocker source | Safety/rule/state authority | INVALID |

Agent Brain, an LLM, confidence and natural-language rationale have no
invalidation authority. A hard block cannot be defeated by confidence.

## Admission

`EventAdmissionService` applies this deterministic order:

```text
Contract validation -> authority -> scene/incident/plan scope
-> subject/type -> snapshot/version -> effective time/order -> duplicate ID
```

The event must reference the active scene and incident, the active PlanVersion
unless it is an allowed global resource event, an existing exact subject, and
the dependency's source version/snapshot. Future, stale, out-of-order,
superseded, ambiguous and unauthorized critical events are rejected or fail
closed. Rejected results preserve stable reason codes and never enter the
propagation engine. Duplicate IDs return `DUPLICATE` and do not create another
run or revocation.

## Direct mapping

`DirectInvalidationMapper` matches canonical `PlanDependency` records by
subject ID, dependency type, source version, snapshot and optional state field.
It reports dependency, ACTAH node and hyperedge IDs plus ambiguity, criticality
and hard-block facts. Text similarity and severity thresholds are not used.
Unrelated state is rejected at admission. A matched event that deterministically
leaves a dependency VALID is recorded as a match but is not an impact-closure
seed.

## Time and ordering policy

`observed_at <= received_at`, while `effective_at` determines when the change is
eligible to affect assurance. A critical event whose authoritative order cannot
be established does not overwrite newer state. Source-version regression and
snapshot-lineage mismatch are explicit admission failures. Event JSON
round-trips in UTC and retains provenance and authority.

## Evidence

Contract/admission tests cover all eight types, illegal type/subject/time,
Agent Brain authority, scope mismatch, unknown subject, duplicate ID,
out-of-order input, exact version/snapshot/field matching and stable identity.
The offline Rule supersession event is
`ACHANGE_0C87EF82E591C5137E4BFEB7` for the fixed Prompt 5 fixture.
