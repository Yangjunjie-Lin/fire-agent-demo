# 中文文档索引

本目录只保留当前主线文档。文档的作用不是记录历史阶段，而是让读者快速理解项目目的、架构、模块、创新点、运行流程和评估方式。

## 当前主线

```text
Rule-Evidence-State Fusion + Safety-Constrained Agent
+ SAFE-Router / Supervisor Agent Brain
```

项目目标是构建一个面向消防应急辅助决策的研究原型，把静态法规 / SOP / 案例知识、GraphRAG-ready evidence、动态现场状态、Supervisor routing、规则-证据-状态融合、安全检查、HITL 和受约束 briefing 组织成一条可运行、可测试、可评估的研究流程。

当前阶段的重点已经从“整体流程能否跑通”转为：

```text
Online Demo Mainline Enhancement with Supervisor Agent
```

当前不继续大改总体架构，也不继续堆小 demo，而是围绕在线 demo 主线增强清晰度、证据链、安全边界、LLM 受限推理质量和汇报展示效果。

## 推荐阅读顺序

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 项目目的、当前主线、边界和阶段目标 |
| 1 | [01 系统架构](01-系统架构.md) | 整体架构、三层集成、SAFE-Router 在线位置 |
| 2 | [02 方法论与创新点](02-方法论与创新点.md) | 核心创新点、方法论、研究问题 |
| 3 | [03 运行测试与下一步计划](03-运行测试与下一步计划.md) | 脚本结构、测试结构、运行命令、后续计划 |
| 4 | [专项突破日志](专项突破日志/README.md) | 各板块专项突破记录、冻结边界、运行核对 |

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

## 当前在线主线

```text
Scenario Input
→ SAFE-Router / Safety-Aware Fire Emergency Router
→ Stage 1 Input Understanding
→ 4A Rule Filtering
→ 4B Evidence Grounding / GraphRAG-ready Evidence
→ 4C Dynamic State
→ Risk Assessment
→ Stage 2 LLM-primary Constrained Evidence Reasoning
→ Safety Checker
→ HITL Gate
→ Stage 3 Natural Language Composition
→ Final Gated Briefing
```

SAFE-Router 当前视为冻结模块。后续只围绕整体流程接入、报告展示、证据链、动态状态、安全门控和评估进行主线增强，不轻易修改 SAFE-Router 核心 routing policy。

## 文档边界

- 不维护历史阶段流水账；专项突破记录统一放入 `专项突破日志/`。
- 不把旧 demo / smoke / compatibility wrapper 作为主线文档内容。
- 不把当前原型描述成生产系统。
- 不声称系统能替代现场指挥或真实应急流程。
- 旧内容以 Git history 为准，当前文档只服务主线。
