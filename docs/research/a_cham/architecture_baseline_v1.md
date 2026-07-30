# Architecture Baseline v1

## Audit identity

The executable registry is
`src/fire_agent_demo/runtime/contracts/stage_registry.py`, and cross-stage
validation is in `src/fire_agent_demo/runtime/contracts/stage_contracts.py`.
The registry expands the compact canonical architecture with incident parsing,
selected-module execution, and ESCP internal component IDs. This is an
implementation refinement, not a different top-level architecture.

## Canonical runtime map

| Stage | Package and public entry | Input contract | Output contract | Authority | LLM | Action creation | Approval | Release | Tests | Schema/config | Fallback |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Input normalization and parsing | `runtime.stages.input`; `canonicalize_input`, `prepare_incident_shell` | raw scenario | `canonical_input`, `incident_shell_v1` | canonical input only | No | No | No | No | `tests/stages/input` | input validators; runtime config | validation error fails closed through Supervisor |
| SAFE-Router | `runtime.stages.routing`; `build_routing_plan` | canonical input and shell | `routing_plan`, `safe_router_v2` | classification, risk tags, evidence/state requirements, module routing | No | No | No | No | `tests/stages/routing` | routing models/config | ablation or dependency failure marks degraded and requires HITL |
| Context Providers | `runtime.stages.context`; `execute_selected_modules` | routing plan, resources, selected tools | rule/evidence/state payloads and execution trace | provider execution only | No | No | No | No | `tests/stages/context`, `tests/dynamic_state` | evidence/state contracts; resource config | skipped or unavailable modules are explicit and fail closed where required |
| Context Assurance Fusion | `runtime.stages.context.fusion`; `build_evidence_registry` | rules, evidence, dynamic tools, incident | `evidence-registry-v2` registry | provenance, coverage, conflicts, confirmations, IDs | No | No | No | No | `tests/stages/context/evidence`, `tests/stages/decision/escp` | registry fields; no A-CHAM schema yet | missing records remain gaps, not invented facts |
| Risk Assessment | `runtime.stages.risk`; `run_risk_confidence_assessment` | fused context | `risk_confidence_assessment_v1` | risk/confidence/uncertainty/degraded state | No | No | No | No | `tests/stages/risk` | risk and safety config | deterministic scores and gate reason; no model override |
| Agent Brain | `runtime.stages.decision.agent_brain`; `run_agent_brain_with_mode`, `run_llm_agent_brain` | deterministic decision envelope | bounded candidate selection and structured reasoning | candidate selection only; handoff to ESCP | **Yes, sole online model stage** | **No; catalog only** | No | No | `tests/stages/decision/agent_brain`, `tests/security/safety` | `schemas/agent_brain_v3/`; shared LLM/runtime config | off/mock/API schema failure falls back to deterministic baseline |
| ESCP | `runtime.stages.decision.escp`; `run_escp` | catalog candidates, supports, risk, registry | `escp-agent-decision-v1` | planning, scoring, verification, proof support, bounded revision | No | **No; candidate plans only** | No | No | `tests/stages/decision/escp`, `tests/integration/pipeline` | ESCP schema/config | no eligible or invalid plan clears selected actions and requires HITL |
| Safety Assurance | `runtime.stages.safety.checker`; `run_safety_checker` | ESCP verified result and context | `safety-decision-v2`, assurance certificate | final assistive action safety | No | No | Yes, safety approval only | No | `tests/stages/safety/checker`, `tests/security/safety` | `schemas/runtime/safety/`, safety policy | unavailable policy/input/schema is fail closed |
| Human Confirmation Gate | `runtime.stages.safety.hitl`; `run_human_in_the_loop` | safety result and responses | HITL status, tasks, receipt | human confirmation state | No | No | Human confirmation state only | No | `tests/stages/safety/hitl`, `tests/security/release` | HITL receipt contract | missing responses remain pending; hard blocks cannot be cancelled |
| Proof-Carrying Composer | `runtime.stages.output.composer`; `build_composition_result` | approved projections, safety, HITL, evidence | structured briefing, content units, render plan | presentation only | No | No | No | No | `tests/stages/output/composer`, `tests/architecture/test_output_authority_ownership.py` | `schemas/runtime/output/`; composer policy | preserves blocks and source hashes; no release classification |
| Release Assurance Gate | `runtime.stages.output.final_gate`; `apply_final_gate` | briefing, safety, HITL, risk, evidence, render plan | final response and release certificate | final visibility/release | No | No | No | **Yes** | `tests/stages/output/final_gate`, `tests/security/release` | output schemas and release policy | integrity, authority, language, citation, or policy failure withholds actions |

## Control and offline planes

| Plane | Entry | Authority status | Evidence |
| --- | --- | --- | --- |
| Pipeline Supervisor | `runtime.pipeline.PipelineSupervisor` | scheduling, validation, timeout, cancellation, trace; no decision/approval/release authority | `runtime/pipeline/supervisor.py`, `tests/integration/pipeline/test_supervisor_control_plane.py` |
| Scenario/Evaluation | `control_planes.scenario_runner`, `control_planes.evaluation` | evaluation artifacts only; external judge is not runtime | `scripts/maintenance/check_evaluation_architecture.py`, `tests/architecture/test_evaluation_system_separation.py` |
| Resource Admin/Refresh | `control_planes.resource_admin`, `control_planes.resource_refresh` | offline assets, review, indexes; not online action authority | resource control-plane modules and integration tests |
| Compatibility | `compatibility/*` and deprecated facades | import/legacy payload support only | `tests/architecture/test_deprecated_import_registry.py`, `test_no_legacy_runtime_imports.py` |

## Global failure and safety invariants

- Supervisor rejects missing runtime config/resource bundle and any non-false
  `real_world_execution_allowed` or `allow_persist`.
- Stage contracts validate order, required authority fields, action-set
  subsets, proof alignment, citation resolution, visibility, and LLM traces.
- Every online output must retain `real_world_execution_allowed: false` and
  the runtime configuration must retain `allow_persist: false`.
- The current default resource configuration uses dynamic backend `none` and
  does not inject default mock state (`configs/resources/default_v1.yaml`).

## Baseline conclusion

Status: `PASS` for the implemented single-run canonical authority chain;
`PARTIAL` for A-CHAM readiness because temporal versioning and incremental
maintenance are not part of these contracts.
