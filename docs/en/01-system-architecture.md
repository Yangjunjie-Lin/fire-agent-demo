# System Architecture

This is the canonical English architecture narrative. The physical package layout follows the same authority chain:

```text
Raw Scenario Input
→ Input Canonicalization
→ Incident Parsing
→ SAFE-Router
→ Selected Normative Rule Context / Knowledge-Evidence Context / Operational State Context Execution
→ Rule–Evidence–State Fusion
→ Risk + Confidence Assessment
→ Agent Brain
→ ESCP Planning + Verification
→ Safety Checker
→ HITL Gate
→ Deterministic Composer
→ Final Gate
→ User-Visible Briefing or Blocked Response
```

The canonical stage order, stage IDs, responsibilities, model boundary, and required output fields have one source: `src/fire_agent_demo/runtime/contracts/stage_registry.py`. Pipeline code orchestrates these stages; it does not own their decisions.

Image capability is contained inside Selected Context Provider Execution. SAFE-Router selects `VISUAL_OBSERVATION` only from image-media presence; the provider emits strict `VisualObservationV1` JSON; Context Assurance Fusion retains provenance and conflicts; Risk Assessment alone interprets risk. The detector calls no LLM. Agent Brain remains the only online LLM stage and sees registry JSON, never image bytes or framework objects. Composer presents approved deterministic projections and Final Gate retains release authority. See [Fire Vision Observation Module](design/fire-vision-observation-module.md).

The context-provider branch is explicit:

```text
Context Providers
├─ Normative Rule
├─ Knowledge-Evidence
├─ Operational State
└─ Visual Observation Provider
```

Visual failure is fail-closed: `no_detection` is not evidence that fire is absent,
and `unavailable`, `timeout`, `model_error`, invalid input, or incomplete provenance
cannot reduce the non-visual risk baseline. Risk adds only a non-negative visual
increment. JSON remains the machine authority; natural language is projection only.

## Authority boundaries

| Stage | Authority | Explicit non-authority |
| --- | --- | --- |
| SAFE-Router | deterministic classification, risk tagging, evidence requirements, and module routing | no action selection and no LLM |
| Agent Brain | candidate selection, priority, and support binding inside the allowed action catalog | cannot invent actions, weaken mandatory blocks/confirmations, or release output |
| ESCP | candidate planning, scoring, proof support, verification, bounded revision, and selected plan | cannot bypass Safety or HITL |
| Safety Checker | final assistive action-safety decision | no new candidates, real-world execution, or output release |
| HITL | human confirmation state and receipts | cannot restore blocked or revision-required actions |
| Composer | deterministic presentation of approved source projections | cannot approve actions or alter safety state |
| Final Gate | output visibility and release | cannot make an unsafe action safe |

`MODEL_BACKED_ONLINE_STAGES == {"agent_brain"}`. `llm_mock` and `llm_api` use the same strict schema, semantic validation, and deterministic merger. Invalid JSON, unknown IDs, authority fields, missing mandatory actions, weakened confirmations, or other invariant failures cause a complete deterministic fallback.

## Safety and proof-carrying release

Safety Checker consumes the verified ESCP result and independently evaluates authority, obligations, proof/evidence, temporal state, conflicts, mandatory blocks, HITL requirements, policy precedence, and risk × confidence. Its assurance certificate is a deterministic audit-integrity certificate, not a signature, formal proof, production certification, or permission for execution.

Composer projects only Safety-approved actions into typed content units. Final Gate checks safety, HITL state, confidence/degradation constraints, content integrity, and release policy. When release is withheld, the complete briefing remains audit-only in `internal_briefing`; user-visible content contains no assistive action titles or instructions.

## Physical layers

```text
src/fire_agent_demo/
├── runtime/          # contracts, pipeline orchestration, online stages
├── shared/           # configuration, LLM transport, resources, security, serialization
├── control_planes/   # scenario/evaluation and offline resource management
└── compatibility/    # zero-business-logic deprecated import support
```

Runtime packages may depend on runtime contracts and shared infrastructure. Shared infrastructure cannot import runtime or control planes. Online runtime cannot import control planes or compatibility shims. Compatibility shims may point inward to canonical packages but never own stage logic.

Pipeline Supervisor is the runtime control plane. It validates requests, configuration, resources, deadlines, cooperative cancellation, stage contracts, cross-stage invariants, and single-model-boundary records. Evaluation/DeepEval is an external evaluation plane. Resource Admin and Static Refresh form an offline resource-management plane. Neither external plane participates in online action authority.

## Invariants

- `real_world_execution_allowed=false`
- `allow_persist=false`
- `paid_api_calls=0` for development gates
- SAFE-Router, ESCP verification, Safety, HITL, Composer, and Final Gate remain deterministic
- model output cannot overwrite authoritative `situation_summary`, risk, evidence, state, blocks, confirmations, or release state

The canonical CLI is `scripts/run_scenario.py`. See [Module-to-Code Map](03-module-code-map.md), [Running and Testing](04-running-and-testing.md), and [Evaluation and Reproducibility](05-evaluation-and-reproducibility.md).
