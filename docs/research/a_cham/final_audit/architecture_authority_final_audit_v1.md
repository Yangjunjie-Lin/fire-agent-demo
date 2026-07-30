# Architecture and Authority Final Audit v1

## Stage matrix

| Stage | Canonical path / entry | Authority | LLM | Action | Approval | Release | Persist | Evidence | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Input | `runtime.stages.input` | canonical input | no | no | no | no | no | stage contracts/tests | VERIFIED |
| SAFE-Router | `runtime.stages.routing.build_routing_plan` | routing | no | no | no | no | no | routing tests | VERIFIED |
| Rule Provider | `runtime.stages.context.rules` | rule facts | no | no | no | no | no | context tests | VERIFIED |
| Evidence Provider | `runtime.stages.context.evidence` | evidence/provenance | no | no | no | no | no | evidence tests | VERIFIED |
| State Provider | `runtime.stages.context.state` | operational state | no | no | no | no | config-gated | state tests | VERIFIED |
| Context Fusion | `runtime.stages.context.fusion.build_evidence_registry` | fused context | no | no | no | no | no | fusion/ESCP tests | VERIFIED |
| Risk | `runtime.stages.risk.run_risk_confidence_assessment` | risk/confidence | no | no | no | no | no | risk tests | VERIFIED |
| Agent Brain | `runtime.stages.decision.agent_brain.run_agent_brain_with_mode` | constrained candidates only | sole online | catalog only | no | no | no | caller/schema tests | VERIFIED |
| ESCP | `runtime.stages.decision.escp.run_escp` | plan/verification | no | select catalog candidates | no | no | no | ESCP/pipeline tests | VERIFIED |
| Safety | `runtime.stages.safety.checker.run_safety_checker` | action safety | no | no | safety only | no | no | safety tests | VERIFIED |
| HITL | `runtime.stages.safety.hitl.run_human_in_the_loop` | confirmation | no | no | human only | no | no | HITL tests | VERIFIED |
| Composer | `runtime.stages.output.composer.build_composition_result` | presentation only | no | no | no | no | no | projection tests | VERIFIED |
| Final Gate | `runtime.stages.output.final_gate.apply_final_gate` | final visibility/release | no | no | no | sole | no | release tests | VERIFIED |
| Supervisor | `runtime.pipeline.PipelineSupervisor` | scheduling only | no | no | no | no | no | control-plane tests | VERIFIED |
| Evaluation | `control_planes.evaluation` | non-authoritative metrics | optional external judge | no runtime action | no | no | evaluation-only | isolation scan | VERIFIED |
| Resource Refresh | `control_planes.resource_refresh` | offline resource maintenance | no runtime model | no | review only | no | explicit offline | isolation tests | VERIFIED |
| A-CHAM | `runtime.assurance.*` explicit services | offline assurance maintenance | no; optional MARP proposer defaults off | catalog bounded | consumes authorities | never overrides | explicit DB | assurance tests | VERIFIED IN OFFLINE SCOPE |

## Invocation and authority inventories

- Provider SDK import points: `shared/llm/client.py` and evaluation-only
  `shared/llm/probe.py` (2 files). Actual runtime transport caller: Agent Brain
  only. External OpenAI-compatible and Anthropic judge adapters are optional
  evaluation paths with `enforce_runtime_boundary=false` and no runtime write.
- Runtime online LLM call sites: one Agent Brain adapter path; illegal runtime
  call sites: 0. Prompt 11 added transport-level sync/async/mock caller rejection
  for every default runtime client.
- Action paths: catalog -> Agent Brain candidate -> ESCP plan -> Safety -> HITL
  -> Composer projection -> Final Gate visibility. MARP consumes a frozen
  catalog and rejects external IDs. Catalog bypass count: 0.
- Certificate issuance: initial adapter compilation, accepted MARP lifecycle,
  and derived selective-reverification issuance. Agent Brain/Composer never
  issue. Revocation: certificate repository one-way revocation and Prompt 6
  invalidation lifecycle; old certificates are immutable.
- Release path: `apply_final_gate` only. Compatibility facades forward or
  retain non-executable legacy output; they cannot add visibility.

## Audit results

`check_canonical_architecture.py` reported zero forbidden dependencies, online
LLM imports outside Agent Brain, release authorities outside Final Gate,
Composer action creation, import cycles, paid API calls, or true real-world
execution flags. `check_evaluation_architecture.py` reported all cross-plane
finding counts zero. Safety override, HITL override, Final Gate bypass, second
Supervisor, second Agent Brain, and evaluation authority leakage counts are 0.

Final status: **VERIFIED**, conditional on the repository AST/contract scope;
this is not a proof against unreviewed future code.

