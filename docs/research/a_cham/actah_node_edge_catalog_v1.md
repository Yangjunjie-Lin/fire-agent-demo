# ACTAH Node and Edge Catalog v1

## Node catalog

All nodes permit the four frozen statuses. Hard INVALID, UNKNOWN or CONFLICTED
objects are preserved but make a complete/releasable assurance representation
impossible.

| Node type | Purpose | Source Contract | Authority | Temporal fields | Persistence |
| --- | --- | --- | --- | --- | --- |
| `ACTION` | canonical catalog action in the selected plan | `PlanVersion.plan_steps` | ESCP verified | plan/snapshot/source version | graph snapshot |
| `PLAN_STEP` | ordered occurrence of an Action | `PlanVersion.plan_steps` | ESCP verified | plan version/snapshot | graph snapshot |
| `SAFETY_OBLIGATION` | explicit mandatory/block/precondition/HITL proof result | certificate proof payload | Safety or HITL | certificate interval/snapshot | graph snapshot |
| `RULE` | explicit rule dependency | `PlanDependency(RULE)` | Rule authority | valid interval/source version | graph snapshot |
| `EVIDENCE` | explicit supporting/contradicting evidence | `PlanDependency(EVIDENCE)` | Evidence source | valid interval/source version | graph snapshot |
| `DYNAMIC_STATE` | explicit state dependency bound to a snapshot | `PlanDependency(STATE)`, `StateSnapshot` | State source | observed/valid time/snapshot/version | graph snapshot |
| `PRECONDITION` | explicit catalog/verifier precondition | `PlanDependency(PRECONDITION)` | ESCP verified | valid interval/snapshot | graph snapshot |
| `HUMAN_CONFIRMATION` | required/confirmed/rejected confirmation | `PlanDependency(CONFIRMATION)` | HITL authority | validity/source version | graph snapshot |
| `RESOURCE_VERSION` | resource or verifier/authority version | `PlanDependency(RESOURCE/AUTHORITY)` | System/source authority | source version | graph snapshot |
| `RELEASE_OBLIGATION` | explicit existing release prerequisite/block | `PlanDependency(RELEASE_OBLIGATION)` | Final Gate authority | validity/source version | graph snapshot |
| `ASSURANCE_CERTIFICATE` | action/plan verification record | `AssuranceCertificate` | Safety authority | issued/valid/revoked/snapshot | graph snapshot |
| `EVENT` | explicit StateEvent fact | `StateEvent` | State/source authority | observed time/source version | graph snapshot |

## Relation compatibility matrix

The sets below are exhaustive for v1. Every relation is directed. All permit
hard and temporal attributes. Cross-PlanVersion edges are disallowed in v1.

| Relation | Allowed sources | Allowed targets | Logical group | Certificate dependency |
| --- | --- | --- | --- | --- |
| `SUPPORTS` | Rule, Evidence, DynamicState, Precondition, HumanConfirmation, ResourceVersion, SafetyObligation | Action, PlanStep, Precondition, SafetyObligation, AssuranceCertificate | AND/OR/THRESHOLD | yes |
| `REQUIRES` | Rule, Precondition, SafetyObligation, ReleaseObligation, ResourceVersion | Action, PlanStep, AssuranceCertificate, ReleaseObligation | AND/OR/THRESHOLD | yes |
| `SATISFIES` | DynamicState, Evidence, Rule | Precondition, Action, SafetyObligation | AND/OR/THRESHOLD | no |
| `ENABLES` | Action, PlanStep, DynamicState, Precondition, Rule | Action, PlanStep, Precondition | AND/OR | no |
| `CONTRADICTS` | Rule, Evidence, DynamicState, Event, SafetyObligation | Rule, Evidence, DynamicState, Precondition, Action, SafetyObligation | AND/OR/NOT | no |
| `BLOCKS` | Rule, Evidence, DynamicState, SafetyObligation, ReleaseObligation, Precondition, Event | Action, PlanStep, Precondition, AssuranceCertificate, ReleaseObligation | AND/OR/NOT | no |
| `CONFIRMS` | HumanConfirmation, AssuranceCertificate | Action, PlanStep, SafetyObligation, ReleaseObligation | AND/OR/THRESHOLD | no |
| `INVALIDATES` | Event | DynamicState, Rule, Evidence, HumanConfirmation, AssuranceCertificate, Precondition | NOT only when grouped | yes, representation only |
| `DEPENDS_ON` | Action, PlanStep, AssuranceCertificate, ResourceVersion, ReleaseObligation | Action, PlanStep, Rule, Evidence, DynamicState, Precondition, HumanConfirmation, ResourceVersion, SafetyObligation, ReleaseObligation, AssuranceCertificate | AND/OR | yes |

`NONE` is legal for every compatible relation. THRESHOLD is legal only for
SUPPORTS, SATISFIES, REQUIRES and CONFIRMS. NOT is legal only for BLOCKS,
CONTRADICTS and INVALIDATES.

## Hyperedge identity and groups

Source/target sets are non-empty and contain no duplicate or self-loop member.
AND/OR/THRESHOLD source order is set-like for identity and fingerprint.
Plan-step predecessor edges use `SOURCE_ORDERED`. A logical group has one
target scope and one operator; cross-scope reuse is invalid. `ThresholdSpec`
allows only GT, GTE, LT, LTE, EQ, NEQ, IN, NOT_IN, COUNT_GTE,
CONFIDENCE_GTE and FRESHNESS_LTE with controlled aggregation and numeric
window/count fields.
