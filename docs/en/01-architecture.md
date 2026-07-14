# Architecture (alias)

> Prefer [`01-system-architecture.md`](01-system-architecture.md). Canonical diagrams: [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md).

## Mainline Summary

```text
Scenario / Dataset Input
→ SAFE-Router Stage 1–5
→ Selected 4A / 4B / 4C
→ Risk / Confidence
→ Safety Checker + HITL
→ Final Gated Briefing
→ Evaluation Record
```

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
