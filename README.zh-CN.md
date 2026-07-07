# 消防应急智能体研究原型

[English](README.md) | 中文说明

本项目是一个面向消防应急辅助决策的 **Rule-Evidence-State Fusion with AI Semantic Adapter, SAFE-Router and Safety-Constrained Agent** research prototype。

> 本项目仅用于研究与本地实验，不授权任何真实世界应急执行、现场设备控制或自动化应急响应。

## 一句话方法论

```text
AI 语义辅助归一化 + deterministic SAFE-Router + 规则-证据-状态融合 + 安全约束 LLM briefing
```

核心思想是：消防应急辅助决策不能只依赖 LLM 的自由判断，也不能只依赖静态规则。系统需要把受控自然语言语义整理、deterministic supervisor routing、受控静态知识刷新、规则、证据、动态状态、风险评估、Safety Checker、HITL 和 final gated briefing 组织成一条可审计、可测试、可评估的链路。

## 当前主线

```text
Scenario Input
→ AI Semantic Adapter scaffold
→ deterministic behavior parsing / input understanding
→ SAFE-Router / Safety-Aware Fire Emergency Router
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

AI Semantic Adapter 是一个可选、非最终决策的语义辅助层。当前分支里它是一个受控 scaffold，默认 **不调用外部 AI API**。它可以输出 normalized scenario、suggested features、evidence query terms 和 ambiguity notes；但它不能决定 required tools、HITL level、degraded mode 或 final routing。

SAFE-Router 仍然是 deterministic policy kernel。它负责验证 routing features、应用显式 fire-safety policy table、检查依赖、暴露 capability gap、分类 HITL level、阻断 real-world actuation。它不是最终决策器。

## AI 调用边界

按一个完整 scenario pipeline 计算，当前预期 API 调用次数是：

```text
AI Semantic Adapter: 默认 0 次
SAFE-Router: 0 次
4A / 4B / 4C / Risk: 0 次
LLM-primary Agent Brain: 最多 1 次，仅在 LLM config 可用时触发
Safety Checker / HITL / Composer: 0 次
```

SAFE-Router 300-case 专项评估仍然是 router-only evaluation，不调用 AI API。

## SAFE-Router 大样本评估分支

本分支将 SAFE-Router 模块级 reference cases 扩展为 **300 条人工构造 routing cases**。

```text
case_count = 300
category_count = 20
cases_per_category = 15
```

数据固定路径为：

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

评估脚本会从 JSONL 非空行数自动生成 `case_count`。测试文件也会从同一个 reference case 文件动态读取数量，因此后续继续扩展样本时不需要再手动修改测试常量。

Baseline / ablation 设计保持不变：

```text
proposed:
SAFE-Router

baselines:
fixed_all_tools
minimal_keyword_router
legacy_query_router

ablations:
SAFE-Router_ablation_no_dependency_check
SAFE-Router_ablation_no_hitl_calibration
SAFE-Router_ablation_no_capability_gap
```

SAFE-Router 评估脚本使用轻量 router-only evaluation payload，不再为每条 reference case 运行完整的下游 evidence retrieval / dynamic tools 路径。

## 核心方法

```text
Controlled Static Knowledge Refresh / Scrapy-based Update Pipeline
+ Static Knowledge / KG / GraphRAG-ready Evidence
+ AI Semantic Adapter scaffold for semantic normalization and query-term generation
+ SAFE-Router / deterministic supervisor policy kernel
+ Action-level GraphRAG Evidence Traceability
+ Dynamic REG / Event-driven Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

项目关注的问题是：在消防应急辅助决策中，AI 语义辅助、deterministic SAFE-Router、规则、证据、动态状态和安全边界的组合是否能提升复杂自然语言理解、风险判断、证据覆盖、安全阻断、HITL 触发、知识更新可控性、动态不确定性处理和可解释性。

## 当前代码映射

```text
scripts/_core_pipeline.py                         当前 full-pipeline glue
src/fire_agent_demo/agent/semantic_adapter.py     AI Semantic Adapter scaffold
src/fire_agent_demo/agent/supervisor_brain.py     SAFE-Router policy kernel
src/fire_agent_demo/agent/llm_brain.py            optional LLM-primary analysis layer
scripts/modules/                                  模块级 review entrypoints
scripts/integration/                              集成运行入口
scripts/evaluation/                               评估 / ablation 入口
tests/evaluation/data/brain_router/               SAFE-Router reference benchmark
```

`admin` 可以保留为展示 / orchestration 工具，但它不再是 scripts 和 tests 的组织中心。

## 推荐运行路线

### 1. SAFE-Router 专项评估

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py
```

需要完整 case-level 输出时再加 `--show-cases`。大样本下建议重定向到文件：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases > safe_router_eval_verbose.json
```

### 2. 单模块运行

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_safe_router.py
python scripts/modules/04_run_kg_graphrag_evidence.py
python scripts/modules/05_run_dynamic_state.py
python scripts/modules/06_run_rule_evidence_state_fusion.py
python scripts/modules/07_run_safety_hitl_llm_boundary.py
python scripts/modules/08_run_llm_briefing.py
```

### 3. 三层集成运行

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

数据集模式：

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 4. 其他评估运行

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
```

## 测试命令

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules/brain_router -v
python -m unittest discover tests/modules -v
python -m unittest discover tests/integration -v
python -m unittest discover tests/evaluation -v
python -m unittest discover tests -v
```

## 文档索引

当前中文主文档从这里开始：

- [中文文档索引](docs/zh-CN/README.md)
- [项目概览](docs/zh-CN/00-项目概览.md)
- [系统架构](docs/zh-CN/01-系统架构.md)
- [AI Semantic Adapter 专项说明](docs/zh-CN/专项突破日志/04-AI-Semantic-Adapter.md)
- [方法论与研究叙事](docs/zh-CN/02-方法论与研究叙事.md)
- [创新点与模块映射](docs/zh-CN/03-创新点与模块映射.md)
- [运行测试与下一步计划](docs/zh-CN/04-运行测试与下一步计划.md)

## 安全边界

当前允许：

```text
local module execution
local integration execution
local scenario matrix evaluation
module-specific SAFE-Router evaluation
local ablation evaluation
local evaluation report generation
```

当前不允许：

```text
真实应急执行
真实调度
真实传感器控制
LLM 最终决策
SAFE-Router 最终决策
AI Semantic Adapter 最终路由权
未确认覆盖 stable processed assets
```

核心原则：

```text
AI 可以辅助语义整理。
SAFE-Router 基于显式 policy 做最终 routing。
法规与 SOP 结论必须来自 4B retrieved evidence，不能来自模型记忆。
最终 briefing 必须经过 safety-gated 且保持非执行属性。
```

## 下一阶段

当前优先保持 SAFE-Router deterministic evaluation 稳定；之后可以单独比较 deterministic SAFE-Router、SAFE-Router + AI Semantic Adapter、LLM-only router baseline。AI Semantic Adapter 在没有单独受控评估之前只作为 advisory layer，不接管主路由。
