# Architecture (alias)

Composer + Final Gate M3 preserves the M1 stage order while upgrading the two
existing output stages to proof-carrying composition and selective release.
Only Agent Brain remains model-backed.

> Prefer [`01-system-architecture.md`](01-system-architecture.md). Canonical diagrams: [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md).

## Mainline Summary

```text
Scenario / Dataset Input
→ Input Canonicalization + Incident Parsing
→ SAFE-Router Stage 1–5
→ Selected 4A / 4B / 4C
→ Evidence Registry / Fusion
→ Risk / Confidence
→ Agent Brain
→ ESCP Planning + Verification
→ Safety Checker
→ HITL
→ Deterministic Composer
→ Final Gate
→ User-visible briefing or blocked response
```

Safety Checker is the final assistive action-safety authority, but not an
execution or output-release authority. It calls no LLM and consumes only ESCP
verified selected actions. Repairable failures return to `escp_revision`;
mandatory confirmations go to HITL; hard-blocked actions cannot be restored by
HITL or Composer. Final Gate remains the sole output-visibility and release
authority. See [`safety_checker_m2.md`](safety_checker_m2.md).

## Current Entrypoints

```text
scripts/run_scenario.py
scripts/modules/
scripts/integration/
scripts/evaluation/fireagent_bench/
```

## Test Entrypoints

```text
tests/modules/
tests/integration/
tests/evaluation/
```

## Boundary

```text
research pipeline execution enabled
external operational execution disabled
real_world_execution_allowed = false
```

## Shared chat-model layer

```text
Shared Chat Model Contracts
├─ Generic Config Resolver
├─ OpenAI-Compatible Adapter
├─ Agent Brain Client Factory
└─ DeepEval Judge Adapter (external to the online pipeline)
```

The adapter is the transport protocol; `provider_id` is the configured service
or endpoint identity. Agent Brain remains the only model-backed online
decision stage. DeepEval reuses the transport but cannot import or execute the
pipeline. See [`generic_llm_interface_v1.md`](generic_llm_interface_v1.md).

The canonical execution order, business authority chain, ESCP component order,
stage responsibilities, and critical output fields are frozen by
[`architecture_convergence_m1.md`](architecture_convergence_m1.md). Pipeline
Supervisor and DeepEval remain external control/evaluation planes; neither can
authorize online actions.
