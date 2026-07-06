# 消防应急智能体研究原型

[English](README.md) | 中文说明

本项目是一个面向消防应急辅助决策的 **Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** research prototype。

> 本项目仅用于研究与本地实验，不授权任何真实世界应急执行、现场设备控制或自动化应急响应。

## 一句话方法论

```text
Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent
```

中文表述：

```text
面向消防应急辅助决策的 SAFE-Router 调度、规则-证据-状态融合与安全约束 Agent 框架
```

核心思想是：消防应急辅助决策不能只依赖 LLM 的自然语言判断，也不能只依赖静态规则。系统需要把 supervisor routing、规则、证据、动态状态、风险评估、Safety Checker、HITL 和 final gated briefing 组织成一条可审计、可测试、可评估的链路。

## 当前主线

当前在线主线为：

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
→ Evaluation Record
```

SAFE-Router / Supervisor Agent Brain 当前已经视为 **冻结模块**：它负责安全感知路由、工具调度、依赖检查、能力缺口暴露、degraded mode 和 HITL 分级，不负责生成最终应急处置建议。

## SAFE-Router 冻结状态

SAFE-Router 已完成模块化冻结。冻结依据包括：30 条人工 reference cases、fixed_all_tools / minimal_keyword_router / legacy_query_router 三类 baseline，以及 no_dependency_check / no_hitl_calibration / no_capability_gap 三类 ablation。

当前 SAFE-Router 专项评估结果：

```text
case_count = 30
failed_cases = []
scenario_tool_precision = 1.0
scenario_tool_recall = 1.0
scenario_tool_f1 = 1.0
scenario_over_routing_rate = 0.0
required_routing_decision_precision = 1.0
required_routing_decision_recall = 1.0
required_routing_decision_f1 = 1.0
missing_hitl_rate = 0.0
unnecessary_hitl_rate = 0.0
dependency_pass_rate = 1.0
capability_gap_pass_rate = 1.0
explainability_score = 1.0
```

当前比较方法：

```text
Method 0: fixed_all_tools
Method 1: minimal_keyword_router
Method 2: legacy_query_router
Method 3: SAFE-Router ablation family
```

Ablation family 包括：

```text
SAFE-Router_ablation_no_dependency_check
SAFE-Router_ablation_no_hitl_calibration
SAFE-Router_ablation_no_capability_gap
```

解释：SAFE-Router 当前作为稳定 supervisor routing layer 使用。后续不再继续调 routing policy，除非新增 reference cases 暴露明确失败；下一步重点转向下游证据 grounding、动态状态展示、安全/HITL 展示、final briefing 和更大范围 scenario matrix evaluation。

## 核心方法

```text
Static Knowledge / KG / GraphRAG-ready Evidence
+ SAFE-Router / Supervisor Agent Brain
+ Dynamic REG / Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

项目关注的问题是：在消防应急辅助决策中，规则、证据、动态状态、Supervisor routing 和安全边界的组合是否能提升风险判断、证据覆盖、安全阻断、HITL 触发和可解释性。

## 主线入口

```text
scripts/_core_pipeline.py
scripts/modules/
scripts/integration/
scripts/evaluation/
```

测试入口：

```text
tests/modules/
tests/integration/
tests/evaluation/
```

`admin` 可以保留为展示 / orchestration 工具，但它不再是 scripts 和 tests 的组织中心。

## 推荐运行路线

### 1. 单模块运行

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

### 2. 三层集成运行

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

数据集模式：

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 3. 评估运行

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

## 测试命令

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules -v
python -m unittest discover tests/modules/brain_router -v
python -m unittest discover tests/integration -v
python -m unittest discover tests/evaluation -v
python -m unittest discover tests -v
```

## 文档索引

当前中文主文档从这里开始：

- [中文文档索引](docs/zh-CN/README.md)
- [项目概览](docs/zh-CN/00-项目概览.md)
- [系统架构](docs/zh-CN/01-系统架构.md)
- [方法论与创新点](docs/zh-CN/02-方法论与创新点.md)
- [运行测试与下一步计划](docs/zh-CN/03-运行测试与下一步计划.md)
- [专项突破日志](docs/zh-CN/专项突破日志/README.md)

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
未确认覆盖 stable processed assets
```

核心原则：

```text
research pipeline execution enabled
external operational execution disabled
```

## 下一阶段

下一阶段不是继续重写 SAFE-Router，也不是继续堆 demo，而是：

```text
Online Demo Mainline Enhancement with SAFE-Router-enabled Supervisor Trace
```

优先级：

1. 保持 SAFE-Router 模块冻结，作为在线主线的 supervisor routing layer。
2. 本地复跑 module / integration / evaluation 命令，确认整体流程稳定。
3. 在 online demo report 中清晰展示 `supervisor_plan`、selected tools、skipped tools、deferred tools 和 routing decisions。
4. 提升 evidence-action binding、citation / provenance 展示。
5. 提升 dynamic state freshness / confidence / stale handling 展示。
6. 强化 Safety Checker、HITL 和 final gate 在最终 briefing 中的可见性。
7. 用 scenario matrix 和 ablation 评估下游模块贡献。
