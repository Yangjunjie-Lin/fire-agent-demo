# 中文文档索引

本目录只保留当前主线文档。文档的作用不是记录历史阶段，而是让读者快速理解项目目的、架构、方法论、研究叙事、创新点、模块映射、运行流程、评估方式和当前冻结边界。

## 当前主线

```text
Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent
```

中文表述：

```text
面向消防应急辅助决策的 SAFE-Router 调度、规则-证据-状态融合与安全约束 Agent 框架
```

项目目标是构建一个面向消防应急辅助决策的研究原型，把静态法规 / SOP / 案例知识、受控静态知识刷新、GraphRAG-ready evidence、action-level evidence traceability、动态现场状态、Supervisor routing、规则-证据-状态融合、安全检查、HITL 和受约束 briefing 组织成一条可运行、可测试、可评估、可审计的研究流程。

## 当前阶段状态

当前阶段已经从“整体流程能否跑通”转为：

```text
Online Demo Mainline Enhancement with SAFE-Router-enabled Supervisor Trace
```

SAFE-Router 已完成模块冻结，并作为当前在线主线的稳定 supervisor routing layer 使用。冻结依据包括：

```text
30 human-authored reference cases
fixed_all_tools baseline
minimal_keyword_router baseline
legacy_query_router baseline
SAFE-Router ablation family
```

SAFE-Router 当前核心评估结果为：

```text
failed_cases = []
scenario_tool_f1 = 1.0
required_routing_decision_f1 = 1.0
missing_hitl_rate = 0.0
unnecessary_hitl_rate = 0.0
dependency_pass_rate = 1.0
capability_gap_pass_rate = 1.0
explainability_score = 1.0
```

当前不继续大改总体架构，也不继续堆小 demo，而是围绕在线 demo 主线增强清晰度、证据链、安全边界、LLM 受限推理质量和汇报展示效果。

## 推荐阅读顺序

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 项目目的、当前主线、SAFE-Router 冻结状态、边界和阶段目标 |
| 1 | [01 系统架构](01-系统架构.md) | 整体架构、三层集成、SAFE-Router 在线位置和模块映射 |
| 2 | [02 方法论与研究叙事](02-方法论与研究叙事.md) | 一句话方法论、研究问题、主线叙事、静态/动态统一叙事、安全约束和评估叙事 |
| 3 | [03 创新点与模块映射](03-创新点与模块映射.md) | 主创新、支撑创新、模块映射、输出对象、评估指标和普通方法对比 |
| 4 | [04 运行测试与下一步计划](04-运行测试与下一步计划.md) | 脚本结构、测试结构、运行命令、冻结后下一步计划 |
| 5 | [专项突破日志](专项突破日志/README.md) | 各板块专项突破记录、冻结边界、运行核对和评估记录 |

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
→ 4B Evidence Grounding / Action-level Evidence Bundle
→ 4C Dynamic State / Event-driven Dynamic REG
→ Risk Assessment: Severity + Confidence
→ Stage 2 LLM-primary Constrained Evidence Reasoning
→ Safety Checker
→ HITL Gate
→ Stage 3 Natural Language Composition
→ Final Gated Briefing
→ Evaluation Record
```

SAFE-Router 当前视为冻结模块。后续只围绕整体流程接入、报告展示、证据链、动态状态、安全门控和评估进行主线增强，不轻易修改 SAFE-Router 核心 routing policy。

## 文档边界

- 不维护历史阶段流水账；专项突破记录统一放入 `专项突破日志/`。
- 不把旧 demo / smoke / compatibility wrapper 作为主线文档内容。
- 不把当前原型描述成生产系统。
- 不声称系统能替代现场指挥或真实应急流程。
- 不声称 SAFE-Router、LLM、Safety Checker 或 HITL 中任一模块可以单独完成真实应急决策。
- 旧内容以 Git history 为准，当前文档只服务主线。
