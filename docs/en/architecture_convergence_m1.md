# Architecture Convergence M1

M3 keeps the frozen top-level `deterministic_composer` and `final_gate` stage
IDs. Their accepted implementations now include deterministic composition v2
and Final Gate v3; action authority remains with Safety Checker M2.

M1 is a non-breaking contract freeze. It does not move major directories,
rewrite the orchestrator, change routing/risk/planning/safety algorithms, or
introduce real-world execution.

The executable source of truth is
`src/fire_agent_demo/pipeline/stage_registry.py`. Cross-stage enforcement lives
in `stage_contracts.py`; the orchestrator imports its public execution order
from the registry.

## Two orders with different meanings

`CANONICAL_PIPELINE_ORDER_V1` preserves the existing public execution and
evaluation stage IDs:

```text
input_canonicalizer
→ incident_parsing
→ safe_router
→ selected_module_execution
→ risk_assessment
→ agent_brain
→ escp_candidate_generation
→ escp_plan_scoring
→ escp_verification
→ escp_revision
→ escp_merge
→ safety_checker
→ hitl_gate
→ deterministic_composer
→ final_gate
```

`AUTHORITY_CHAIN_V1` describes business-authority handoff:

```text
Raw Scenario
→ Input Canonicalization
→ Incident Parsing
→ SAFE-Router
→ Selected 4A / 4B / 4C Execution
→ Evidence Registry / Rule–Evidence–State Fusion
→ Risk + Confidence Assessment
→ Agent Brain
→ ESCP
→ Safety Checker
→ HITL Gate
→ Deterministic Composer
→ Final Gate
→ User-visible briefing or blocked response
```

The pipeline order remains a compatibility sequence. The authority chain is
the business decision handoff. ESCP component names are internal to the
top-level ESCP authority and are not promoted to independent online stages:

```text
candidate_plan_generation
→ plan_scoring
→ plan_selection
→ proof_carrying_support
→ plan_verifier
→ bounded_revision
→ adaptive_retrieval
→ merge
```

## External planes

- Pipeline Supervisor is a runtime external control plane. It validates and
  fails closed; it is not a business decision Agent.
- DeepEval is an `external_evaluator`, `not_online_pipeline_stage`, and
  `not_action_authority`.
- Resource Admin / Static Refresh is an offline resource-management plane.

None is an online action-authorization stage.

## Frozen stage authority

| Stage | Responsibility | LLM | Create actions | Approve actions | Release output |
| --- | --- | --- | --- | --- | --- |
| SAFE-Router | Classify, tag risk signals, declare evidence/state needs, route 4A/4B/4C | No | No | No | No |
| Evidence Registry | Unify IDs, provenance, coverage, conflicts, confirmations | No | No | No | No |
| Risk Assessment | Authoritative risk, confidence, uncertainty, degradation | No | No | No | No |
| Agent Brain | Select and prioritize catalog candidates with allowlisted bindings | Yes | No; catalog selection only | No | No |
| ESCP | Generate, score, select, support, verify, and boundedly revise plans | No | No new action IDs | No | No |
| Safety Checker | Revalidate and approve/block/request revision from ESCP-selected actions | No | No | Yes | No |
| HITL Gate | Represent required human confirmation and review state | No | No | No new safety approval | No |
| Deterministic Composer | Build and render a deterministic structured briefing | No | No | No | No |
| Final Gate | Fail-closed visibility filtering and release | No | No | No | Yes |

Agent Brain must emit `planning_authority=escp` and `next_stage=escp`. ESCP
must emit `next_stage=safety_checker`. Safety Checker can approve only
`escp_verified_selected_actions`. Composer cannot add or restore action IDs.
Final Gate can expose only the intersection of Safety-approved actions and
HITL-releasable actions; a blocked response exposes none.

## Frozen output contracts

- Agent Brain: `candidate_actions`, `blocked_actions`,
  `missing_confirmations`, `requires_human_confirmation`, `action_catalog`,
  `decision_envelope`, `planning_authority`, `next_stage`,
  `real_world_execution_allowed`.
- ESCP: `schema_version`, `candidate_plans`, `selected_plan_id`,
  `selected_actions`, `proof_carrying_supports`, `unresolved_uncertainties`,
  `evidence_gaps`, `state_conflicts`, `required_confirmations`,
  `verification_result`, `revision_count`, `retrieval_policy`,
  `real_world_execution_allowed`, `next_stage`.
- Safety: `approved_candidate_actions`, `blocked_actions_enforced`,
  `required_confirmations`, `actions_requiring_revision`,
  `requires_human_confirmation`, `action_authority_source`,
  `real_world_execution_allowed`.
- HITL: `hitl_status`, `hitl_required`, `confirmation_tasks`,
  `requires_human_confirmation`, `real_world_execution_allowed`.
- Composer: deterministic `structured_briefing`, display-ready
  `display_text`, and no action authority.
- Final Gate: `final_status`, `final_response_allowed`, `internal_briefing`,
  `user_visible_response`, `visible_actions`,
  `real_world_execution_allowed`.

Missing authority fields fail contract validation. Existing fields and meanings
remain intact; the compatibility stage strings and schema versions retain v1
identity.

## Model and execution boundaries

`MODEL_BACKED_ONLINE_STAGES=frozenset({"agent_brain"})` is the only online
model-authority definition. SAFE-Router and Composer never call an LLM.
DeepEval may call its separately credentialed external Judge, but never joins
the Pipeline Supervisor trace and never receives action authority.

Every authority output and the pipeline retain
`real_world_execution_allowed=false`.

## M2 refinement within the frozen boundary

Safety Checker M2 refines only the internals of the frozen Safety Checker
stage. It preserves `AUTHORITY_CHAIN_V1`, consumes only
`escp_verified_selected_actions`, and routes bounded repairs to
`escp_revision`. Its policy/obligation engine, temporal and conflict checks,
action decisions, and assurance certificate add no new stage and give Composer
no action authority. The certificate is an audit artifact, not formal proof.
See [`safety_checker_m2.md`](safety_checker_m2.md).
