# Module-to-Code Map

The visual Context Provider lives in `src/fire_agent_demo/runtime/stages/context/vision/`: contracts plus JSON Schema define the authoritative interface, validation secures image/contract input, mock is the default CI backend, Ultralytics is an explicit local-only backend, the normalizer contains third-party output, provider is the canonical entry, and projection is deterministic display-only text. Routing remains in `runtime/stages/routing/`, fusion in `context/fusion/evidence_registry.py`, deterministic risk consumption in `runtime/stages/risk/service.py`, and the unified entry remains `scripts/run_scenario.py`.

The real backend is `ProcessIsolatedUltralyticsAdapter`: a local SHA-256-verified
weight is loaded in a spawn worker. The first inference is reported as `cold`, later
inferences as `cached`; a timeout terminates and joins the worker. Third-party result
objects never cross the adapter boundary. `Pillow` is a base contract dependency;
Ultralytics is optional and excluded from default CI.

This table is the canonical code map. Paths are package-qualified.

| Authority Stage | Canonical Package | Public Entry | Input Contract | Output Contract | Can Call LLM | Can Create Actions | Can Approve Actions | Can Release Output | Tests | Schemas | Configs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Runtime contracts | `fire_agent_demo.runtime.contracts` | `CANONICAL_PIPELINE_ORDER_V1`, `CANONICAL_STAGE_DISPLAY_NAMES_V1` | stage registry | stage contract/invariants | No | No | No | No | `tests/architecture` | stage schemas below | runtime config |
| Input | `fire_agent_demo.runtime.stages.input` | `canonicalize_input`, `prepare_incident_shell` | raw scenario | canonical incident/shell | No | No | No | No | `tests/stages/input` | canonical input schemas | runtime config |
| SAFE-Router | `fire_agent_demo.runtime.stages.routing` | `build_routing_plan` | canonical incident | routing plan | No | No | No | No | `tests/stages/routing` | routing output contract | runtime stage config |
| Context providers + Context Assurance Fusion | `fire_agent_demo.runtime.stages.context` | `execute_selected_modules` | routing plan and resources | rule/evidence/state registry | No | No | No | No | `tests/stages/context` | evidence/state contracts | resource/runtime config |
| Risk | `fire_agent_demo.runtime.stages.risk` | `run_risk_confidence_assessment` | fused context | risk and confidence | No | No | No | No | `tests/stages/risk` | authoritative risk fields | runtime stage config |
| Agent Brain | `fire_agent_demo.runtime.stages.decision.agent_brain` | `run_agent_brain`, `run_agent_brain_with_mode` | canonical decision envelope | bounded candidate selection | Yes | No—catalog only | No | No | `tests/stages/decision/agent_brain` | strict Agent Brain schema | shared LLM/runtime config |
| ESCP | `fire_agent_demo.runtime.stages.decision.escp` | `run_escp` | bounded candidates and supports | verified selected plan | No | candidate plans only | No | No | `tests/stages/decision/escp` | ESCP contracts | runtime config |
| Safety Checker | `fire_agent_demo.runtime.stages.safety.checker` | `run_safety_checker` | canonical ESCP result | safety decision and assurance certificate | No | No | assistive safety only | No | `tests/stages/safety/checker`, `tests/security/safety` | `schemas/runtime/safety/` | `configs/runtime/stages/safety_policy_v2.yaml` |
| HITL | `fire_agent_demo.runtime.stages.safety.hitl` | `run_human_in_the_loop` | safety decision and receipt | confirmation state | No | No | confirmation only | No | `tests/stages/safety/hitl` | safety/HITL fields | safety policy |
| Composer | `fire_agent_demo.runtime.stages.output.composer` | `build_composition_result` | approved source projection | content units, render plan, structured briefing | No | No | No | No | `tests/stages/output/composer`, `tests/security/release` | `schemas/runtime/output/` | `configs/runtime/stages/output_release_policy_v3.yaml` |
| Final Gate | `fire_agent_demo.runtime.stages.output.final_gate` | `apply_final_gate` | safety, HITL, briefing, integrity | user-visible response and release certificate | No | No | No | Yes | `tests/stages/output/final_gate`, `tests/security/release` | `schemas/runtime/output/` | output release policy |
| Pipeline Supervisor | `fire_agent_demo.runtime.pipeline` | `run_full_pipeline`, `PipelineSupervisor` | runtime request/context | pipeline result/report | No | No | No | No | `tests/integration/pipeline`, `tests/security/full_pipeline` | stage contracts | runtime config |
| Scenario / Evaluation | `fire_agent_demo.control_planes.scenario_runner`, `fire_agent_demo.control_planes.evaluation` | scenario CLI and benchmark runners | offline fixtures/datasets | evaluation artifacts | External judge only; disabled in development gates | No | No | No | `tests/evaluation`, `tests/integration/control_planes` | benchmark schemas | evaluation configs |
| Resource Admin / Refresh | `fire_agent_demo.control_planes.resource_admin`, `fire_agent_demo.control_planes.resource_refresh` | resource-admin CLI and dry-run refresh | local resource assets | offline indexes/review artifacts | No | No | human review only | No | `tests/integration/control_planes` | resource schemas | resource config |

Shared model transport lives in `fire_agent_demo.shared.llm`; online call authorization is enforced by `fire_agent_demo.runtime.contracts.invariants`. Compatibility packages contain import forwarding only.

Assurance assets use milestone-neutral paths:

- safety schemas: `schemas/runtime/safety/`
- output/release schemas: `schemas/runtime/output/`
- stage policies: `configs/runtime/stages/`
- safety fixtures: `benchmarks/assurance/safety/`
- release fixtures: `benchmarks/assurance/release/`
- unified runners: `scripts/evaluation/assurance/`
- safety evidence: `outputs/assurance/safety/`
- release evidence: `outputs/assurance/release/`
