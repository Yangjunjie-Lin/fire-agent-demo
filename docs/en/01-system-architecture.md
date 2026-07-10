# System Architecture

The canonical architecture document (flowcharts, SAFE-Router stages, code mapping) is maintained in Chinese:

**→ [`docs/zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md)**

Do not treat this English page as a redesign of those diagrams.

## Mainline summary

```text
Scenario / Dataset Input
→ SAFE-Router Stage 1 (confidence / optional input LLM / signal profiles / parser)
→ SAFE-Router Stage 2–5 (deterministic policy kernel)
→ Selected 4A / 4B / 4C modules
→ Risk Assessment (severity + confidence)
→ LLM-primary Constrained Evidence Reasoning
→ Safety Checker → HITL → Final Gated Briefing
→ Evaluation Record
```

Implementation: `scripts/run_scenario.py` → `scenario_runner` → `pipeline.orchestrator` (`run_full_pipeline`).

## Entrypoints

```text
scripts/run_scenario.py
scripts/modules/
scripts/integration/          # Layer 1 + Layer 2 only
scripts/evaluation/fireagent_bench/
tests/modules/
tests/integration/
tests/evaluation/
```

## Boundary

```text
research pipeline execution enabled
real_world_execution_allowed = false
foundation-model fine-tuning out of scope
```
