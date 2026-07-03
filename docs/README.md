# Documentation

This directory is the navigation hub for the current research mainline.

The canonical documentation is maintained in Chinese under [zh-CN/README.md](zh-CN/README.md).

## Current Mainline

```text
Rule-Evidence-State Fusion + Safety-Constrained Agent
```

The project is currently organized around a run-oriented research pipeline:

```text
core pipeline → module scripts → three-layer integration → evaluation / ablation → tests
```

## Main Docs

| Document | Role |
| --- | --- |
| [中文文档索引](zh-CN/README.md) | Main documentation landing page |
| [00 项目概览](zh-CN/00-项目概览.md) | Project purpose, current mainline, boundaries |
| [01 系统架构](zh-CN/01-系统架构.md) | Architecture, three-layer integration, module mapping |
| [02 方法论与创新点](zh-CN/02-方法论与创新点.md) | Research method, innovation points, evaluation logic |
| [03 运行测试与下一步计划](zh-CN/03-运行测试与下一步计划.md) | Run commands, tests, evaluation workflow, next steps |

## Current Execution Entrypoints

```text
scripts/_core_pipeline.py
scripts/modules/
scripts/integration/
scripts/evaluation/
```

## Current Test Entrypoints

```text
tests/modules/
tests/integration/
tests/evaluation/
```

Historical notes are not part of the current mainline. Use Git history for older documentation states.
