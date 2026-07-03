# 中文文档索引

本目录只保留当前主线文档。文档的作用不是记录历史阶段，而是让读者快速理解项目目的、架构、模块、创新点、运行流程和评估方式。

## 当前主线

```text
Rule-Evidence-State Fusion + Safety-Constrained Agent
```

项目目标是构建一个面向消防应急辅助决策的研究原型，把静态法规 / SOP / 案例知识、GraphRAG-ready evidence、动态现场状态、规则-证据-状态融合、安全检查、HITL 和受约束 briefing 组织成一条可运行、可测试、可评估的研究流程。

当前阶段的重点已经从“多角度 demo 展示”转为：

```text
模块能跑通 → 三层集成能跑通 → 场景集和消融能评估
```

## 推荐阅读顺序

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 项目目的、当前主线、边界和阶段目标 |
| 1 | [01 系统架构](01-系统架构.md) | 整体架构、三层集成、运行链路 |
| 2 | [02 方法论与创新点](02-方法论与创新点.md) | 核心创新点、方法论、研究问题 |
| 3 | [03 运行测试与下一步计划](03-运行测试与下一步计划.md) | 脚本结构、测试结构、运行命令、后续计划 |

## 当前主线入口

```text
scripts/_core_pipeline.py
scripts/modules/
scripts/integration/
scripts/evaluation/
tests/modules/
tests/integration/
tests/evaluation/
```

`admin` 入口可以保留为展示 / orchestration 工具，但它不再是 scripts 和 tests 的组织中心。

## 文档边界

- 不维护历史阶段流水账。
- 不把旧 demo / smoke / compatibility wrapper 作为主线文档内容。
- 不把当前原型描述成生产系统。
- 不声称系统能替代现场指挥或真实应急流程。
- 旧内容以 Git history 为准，当前文档只服务主线。
