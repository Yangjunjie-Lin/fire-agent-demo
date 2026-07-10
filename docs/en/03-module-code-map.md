# Module ↔ Code Map

Thin index. Full mapping: [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md) §9. Chinese thin map: [`../zh-CN/03-模块与代码映射.md`](../zh-CN/03-模块与代码映射.md).

| Layer | Path |
| --- | --- |
| Canonical CLI | `scripts/run_scenario.py` (`--resource-config` / `--runtime-config`) |
| Scenario Runner | `src/fire_agent_demo/scenario_runner/` |
| Pipeline | `src/fire_agent_demo/pipeline/orchestrator.py` |
| Resource Bundle | `src/fire_agent_demo/resources/`, `configs/resources/` |
| Runtime Config | `src/fire_agent_demo/config/`, `configs/runtime/` |
| SAFE-Router Stage 1 | `src/fire_agent_demo/safe_router/semantic_adapter.py` |
| SAFE-Router Stages 2–5 | `src/fire_agent_demo/safe_router/` |
| Assessment | `src/fire_agent_demo/assessment/` |
| Agent layer | `src/fire_agent_demo/agent/` |
| FireAgent-Bench | `src/fire_agent_demo/evaluation/fireagent_bench/` |
| Resource experiments | `src/fire_agent_demo/evaluation/resource_experiments/` |
| Artifact freeze | `src/fire_agent_demo/evaluation/freeze/` |
| Module scripts | `scripts/modules/` |
| Integration L1/L2 | `scripts/integration/` |
| Bench / resource-experiment CLI | `scripts/evaluation/fireagent_bench/` |

Experiment control plane details: [`07-resource-configuration-and-large-scale-experiments.md`](07-resource-configuration-and-large-scale-experiments.md).


## Removed (do not use as mainline)

```text
# removed: scripts/_core_pipeline.py
# removed: scripts/integration/03_run_layer3_full_pipeline.py
# removed: src/fire_agent_demo/agent/semantic_adapter.py
# removed: src/fire_agent_demo/agent/supervisor.py
```
