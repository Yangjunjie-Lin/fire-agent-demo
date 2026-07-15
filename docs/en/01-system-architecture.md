# System Architecture

The current mainline is a **Single-LLM Boundary + External Pipeline Supervisor** architecture. The Agent Brain is the only component allowed to call an LLM. Input handling, routing, resource modules, risk assessment, Safety, HITL, composition, and release are deterministic.

## Business pipeline

```text
Raw Scenario Input
→ Deterministic Input Canonicalization
→ SAFE-Router
  → Scenario Classification
  → Risk Tagging
  → Evidence / Dynamic-State Requirement Detection
  → 4A / 4B / 4C Module Routing
→ Selected Business Modules
→ Rule-Evidence-State Fusion
→ Risk + Confidence Assessment
→ Agent Brain                     # only LLM boundary
→ Structured Agent Output
→ Safety Checker
→ HITL Gate
→ Deterministic Natural Language Composer
→ Final Gate
→ Final Briefing
```

## External control plane

`PipelineSupervisor` is outside the business pipeline. It validates the request, runtime configuration, resources, stage order/contracts, timeout behavior, the LLM caller trace, fail-closed policy, provenance, and evaluation records.

The Supervisor does not classify scenarios or choose business modules. SAFE-Router does not manage the global execution lifecycle.

## LLM modes

The single configuration entry is:

```text
agent_brain_mode = deterministic | llm_mock | llm_api
```

Provider failures, timeouts, invalid JSON, and schema violations fall back to the deterministic Agent Brain. Runtime tracing enforces `llm_callers ⊆ {"agent_brain"}`.

## Implementation

| Responsibility | Path |
| --- | --- |
| Canonical entry | `scripts/run_scenario.py` |
| Scenario service | `src/fire_agent_demo/scenario_runner/` |
| Pipeline Supervisor | `src/fire_agent_demo/pipeline/supervisor.py` |
| Stage contracts | `src/fire_agent_demo/pipeline/stage_contracts.py` |
| Business pipeline | `src/fire_agent_demo/pipeline/orchestrator.py` |
| Input canonicalization | `src/fire_agent_demo/input/` |
| SAFE-Router | `src/fire_agent_demo/safe_router/` |
| Agent Brain | `src/fire_agent_demo/agent/` |
| LLM boundary | `src/fire_agent_demo/llm_boundary.py` |
| Deterministic composer | `src/fire_agent_demo/composition/` |

The detailed architecture source of truth is [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md).

## Safety boundary

```text
real_world_execution_allowed = false
allow_persist = false
foundation-model fine-tuning = out of scope
```

Historical semantic-adapter and post-composer briefing designs are archived under [`../archive/legacy_architecture/`](../archive/legacy_architecture/).
