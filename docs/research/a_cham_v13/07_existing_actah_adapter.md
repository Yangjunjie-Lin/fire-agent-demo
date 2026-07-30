# Existing ACTAH Adapter

Every adapter returns `mapping_status`, `mapped_fields`, `unknown_fields`, `unsupported_fields`, `source_object_ids`, and `adapter_version`.

| Current source | v13 target | Status | Non-inference rule |
|---|---|---|---|
| `PlanVersion.plan_steps` minus `completed_step_ids` | `ResidualPlan.remaining_steps` | mapped | preserves order/action/step identity |
| completed plan step | `ExecutedStepSummary` | partial | records only completed-prefix preservation, never the execution log |
| predecessor/dependency step IDs | `CausalLink` | mapped | retains explicit supporter step; does not infer obligation supporter assignment |
| `AssuranceCertificate` | `ProofCommitment` | partial | certificate verification status is never commitment lifecycle |
| certificate `issued_by` | `authority_id` | mapped | preserves explicit string; does not convert authority level into an identity |
| proof payload approval ID | `human_approval_id` | conditional | absent stays unknown |
| ACTAH evidence canonical source | proof-node `source_ids` | mapped | no synthetic source identity |
| ACTAH hyperedge sources | typed proof dependencies/supporter IDs | mapped | graph remains source history, not automatically a PCF |
| A-CHAM confirmation context | `ReleaseContract` | conditional | no contract/episode/dispatch IDs means unsupported, not fabricated |
| old `CertificateLifecycleStatus` | new commitment lifecycle | unsupported | explicitly listed in `unsupported_fields` |

The compatibility adapter can be improved when upstream records gain explicit identities. Its partial output is not proof of adapter completeness.

Current ACTAH permits relation cycles that are not proof-derivation cycles. When such a cycle is detected, the adapter preserves each ACTAH relation in the proof-fact payload, emits no invented proof dependency direction, and reports `proof_derivation_dag_semantics` as unknown. This conservative fallback keeps the history machine-readable without claiming that the ACTAH relation graph was already a proof DAG.
