# 中文文档索引

本目录只保留当前主线文档。文档的作用不是记录历史阶段，而是让读者快速理解项目目的、架构、方法论、研究叙事、创新点、模块映射、运行流程、评估方式和当前安全边界。

## 当前主线

```text
Rule-Evidence-State Fusion with AI Semantic Adapter, SAFE-Router and Safety-Constrained Agent
```

中文表述：

```text
面向消防应急辅助决策的 AI 语义辅助、SAFE-Router 调度、规则-证据-状态融合与安全约束 Agent 框架
```

项目目标是构建一个面向消防应急辅助决策的研究原型，把静态法规 / SOP / 案例知识、受控静态知识刷新、GraphRAG-ready evidence、AI Semantic Adapter、SAFE-Router、action-level evidence traceability、动态现场状态、规则-证据-状态融合、安全检查、HITL 和受约束 briefing 组织成一条可运行、可测试、可评估、可审计的研究流程。

## 当前阶段状态

当前阶段已经从“整体流程能否跑通”转为：

```text
SAFE-Router large-sample evaluation + AI Semantic Adapter / SAFE-Router Stage-1
```

当前关键状态：

```text
SAFE-Router reference cases = 300
AI Semantic Adapter = SAFE-Router Stage-1, runs before deterministic behavior parsing
Stage-1 input LLM API calls = 0 by default
SAFE-Router API calls = 0
LLM-primary Agent Brain API calls = at most 1 per scenario when config is available
```

SAFE-Router Stage 2-5 仍然是 deterministic policy kernel。AI Semantic Adapter / Stage-1 只负责前置语义整理、歧义识别、evidence query terms、input consistency check 和 4B evidence signal profile，不拥有 final routing authority。

## 推荐阅读顺序

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 项目目的、当前主线、边界和阶段目标 |
| 1 | [01 系统架构](01-系统架构.md) | AI Semantic Adapter、SAFE-Router、三层集成和模块映射 |
| 2 | [02 方法论与研究叙事](02-方法论与研究叙事.md) | 一句话方法论、研究问题、主线叙事、静态/动态统一叙事、安全约束和评估叙事 |
| 3 | [03 创新点与模块映射](03-创新点与模块映射.md) | 主创新、支撑创新、模块映射、输出对象、评估指标和普通方法对比 |
| 4 | [04 运行测试与下一步计划](04-运行测试与下一步计划.md) | 脚本结构、测试结构、运行命令、下一步计划 |
| 5 | [AI Semantic Adapter 专项说明](专项突破日志/04-AI-Semantic-Adapter.md) | 新增语义辅助层的目的、边界、schema、评估路线 |
| 6 | [专项突破日志](专项突破日志/README.md) | 各板块专项突破记录、运行核对和评估记录 |
| 7 | [评估文档索引](evaluation/README.md) | FireAgent-Bench 评估入口（详细文档以英文为主） |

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
→ AI Semantic Adapter / SAFE-Router Stage-1
→ optional input LLM interpreter + consistency checker
→ 4B evidence signal profile
→ deterministic behavior parsing / input understanding
→ SAFE-Router Stage 2-5 / Safety-Aware Fire Emergency Router
→ 4A Rule Filtering
→ 4B Evidence Grounding / Action-level Evidence Bundle
→ 4C Dynamic State / Event-driven Dynamic REG
→ Risk Assessment: Severity + Confidence
→ LLM-primary Constrained Evidence Reasoning
→ Safety Checker
→ HITL Gate
→ Natural Language Composition
→ Final Gated Briefing
→ Evaluation Record
```

## 文档边界

- 不维护历史阶段流水账；专项突破记录统一放入 `专项突破日志/`。
- 不把旧 demo / smoke / compatibility wrapper 作为主线文档内容。
- 不把当前原型描述成生产系统。
- 不声称系统能替代现场指挥或真实应急流程。
- 不声称 AI Semantic Adapter、SAFE-Router、LLM、Safety Checker 或 HITL 中任一模块可以单独完成真实应急决策。
- 旧内容以 Git history 为准，当前文档只服务主线。
