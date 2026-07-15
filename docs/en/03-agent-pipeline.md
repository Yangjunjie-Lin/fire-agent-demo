# Agent / Runtime Pipeline

The runtime is an assistive, fail-closed decision-support pipeline. It cannot authorize or execute real-world operations.

## Deterministic input and routing

The input package validates raw text, applies controlled aliases and patterns, preserves uncertainties, detects missing fields, generates query terms, and emits `deterministic_input_canonicalization_v1`.

SAFE-Router consumes that canonical incident and emits a structured `safe_router_v2` plan. It selects only 4A rule filtering, 4B evidence grounding, and 4C dynamic-state tools. Safety, HITL, Agent Brain, and composition remain fixed downstream stages.

## Rule-evidence-state fusion

4A, 4B, and 4C produce structured rules, evidence chunks, graph traces, dynamic states, freshness data, and capability gaps. Risk assessment combines severity and decision-readiness confidence. Unknown, stale, or missing state increases evidence/HITL requirements and may prohibit soft release.

## Agent Brain

The Agent Brain receives a controlled structure containing the canonical incident, routing plan, matched rules, evidence registry, dynamic state, risk assessment, allowed action schema, and blocked-action constraints.

It emits structured candidate actions, blocked actions, missing confirmations, uncertainty flags, and evidence references. It never produces the final user response.

`situation_summary` is copied unchanged from the deterministic Agent Brain and remains the authoritative structured incident state. A validated model may add `llm_situation_assessment` for bounded audit/research reasoning, but Safety Checker, HITL, Composer facts, and the Final Gate never treat that prose as confirmed state. The Stage Contract rechecks mandatory action, block, and confirmation retention for every Agent Brain mode and fallback path.

`agent_brain_mode` is the only model configuration entry:

```text
deterministic
llm_mock
llm_api
```

The provider client records caller identity. Any caller other than `agent_brain` violates the runtime boundary and fails closed.

## Safety, HITL, and composition

Safety Checker deterministically revalidates Agent Brain output from `situation_summary`, `risk_assessment`, `dynamic_state_used`, `blocked_actions`, and `missing_confirmations`. HITL tracks unresolved confirmations. The deterministic composer copies only gated fields into a bilingual template and preserves all identifiers; model assessment text remains audit-only. The final gate checks Safety, HITL, degradation, risk, and confidence before setting `final_response_allowed`.

There is no LLM pass after composition.

## Pipeline Supervisor

`PipelineSupervisor` validates request/config/resource readiness, invokes the business pipeline with a timeout, validates stage contracts, enforces the LLM boundary, and records audit/provenance/evaluation metadata. Failures return a deterministic blocked response.

```text
real_world_execution_allowed = false
```
