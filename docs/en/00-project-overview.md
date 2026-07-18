# Project Overview

**Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** — a research prototype for fire emergency decision support.

This project does not train or fine-tune foundation language models. LLM APIs are used only as constrained inference components.

## Status

```text
Route-first SAFE-Router + FireAgent-Bench + firebench-interop-v1
```

Canonical entry: `scripts/run_scenario.py`. Architecture: [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md).

## Safety boundary

- `real_world_execution_allowed=false`
- No foundation-model SFT / QLoRA / PEFT
- No real sensors, dispatch, or operational execution
- LLM and SAFE-Router do not issue final operational decisions

## Main entrypoints

| Role | Path |
| --- | --- |
| Scenario CLI | `scripts/run_scenario.py` |
| Pipeline | `src/fire_agent_demo/runtime/pipeline/orchestrator.py` |
| SAFE-Router | `src/fire_agent_demo/runtime/stages/routing/` |
| Modules | `scripts/modules/` |
| Integration L1/L2 | `scripts/integration/` |
| Bench / freeze | `scripts/evaluation/fireagent_bench/` |

Chinese overview: [`../zh-CN/00-项目概览.md`](../zh-CN/00-项目概览.md)
