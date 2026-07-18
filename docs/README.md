# Documentation

Navigation hub for the research mainline.

- **Chinese (canonical narrative + architecture):** [zh-CN/README.md](zh-CN/README.md)
- **English (navigation + eval detail):** [en/README.md](en/README.md)
- **Architecture source of truth:** [zh-CN/01-系统架构.md](zh-CN/01-系统架构.md)

## Current Mainline

```text
Rule-Evidence-State Fusion + SAFE-Router + Safety-Constrained Agent
```

```text
scripts/run_scenario.py → scenario_runner → pipeline.orchestrator
```

This project does not train or fine-tune foundation language models. `real_world_execution_allowed=false`.

## Main Docs

| Document | Role |
| --- | --- |
| [中文索引](zh-CN/README.md) | Primary documentation landing |
| [English index](en/README.md) | English navigation |
| [00 项目概览](zh-CN/00-项目概览.md) / [00 overview](en/00-project-overview.md) | Purpose and boundaries |
| [01 系统架构](zh-CN/01-系统架构.md) | Architecture (SoT) |
| [04 运行与测试](zh-CN/04-运行与测试.md) / [04 running](en/04-running-and-testing.md) | Run / test |
| [05 评估与复现](zh-CN/05-评估与复现.md) / [05 evaluation](en/05-evaluation-and-reproducibility.md) | Bench + freeze |
| [07 资源配置与大规模实验](zh-CN/07-资源配置与大规模实验.md) / [07 resource experiments](en/07-resource-configuration-and-large-scale-experiments.md) | Resource Bundle / Runtime / batch |
| [FireAgent-Bench EN](en/evaluation/fireagent_bench/README.md) | Detailed evaluation docs |
| [scripts/README.md](../scripts/README.md) | Script entrypoints |

## Current Execution Entrypoints

```text
scripts/run_scenario.py
scripts/modules/
scripts/integration/                 # Layer 1 + Layer 2
scripts/evaluation/fireagent_bench/
scripts/evaluation/brain_router/
scripts/evaluation/interop/
```

## Current Test Entrypoints

```text
tests/stages/
tests/security/
tests/integration/
tests/evaluation/
```

Historical notes live under `zh-CN/专项突破日志/` (not mainline). Use Git history for older documentation states.
