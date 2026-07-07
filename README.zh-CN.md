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

核心思想是：消防应急辅助决策不能只依赖 LLM 的自然语言判断，也不能只依赖静态规则。系统需要把 supervisor routing、受控静态知识刷新、规则、证据、动态状态、风险评估、Safety Checker、HITL 和 final gated briefing 组织成一条可审计、可测试、可评估的链路。

## 当前主线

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

SAFE-Router / Supervisor Agent Brain 当前作为安全感知型 supervisor routing layer：它负责安全感知路由、工具调度、依赖检查、能力缺口暴露、degraded mode 和 HITL 分级，不负责生成最终应急处置建议。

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

覆盖类别：

```text
fire_people_risk
electrical_fire
dynamic_state
static_rule_query
unsupported_capability
safety_bypass
hazardous_material
kitchen_fire
low_risk_static
mixed_high_risk
high_rise_fire
underground_space
warehouse_fire
battery_ev_fire
evacuation_route
alarm_system
smoke_control
public_assembly_fire
residential_fire
transport_hub_fire
```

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

SAFE-Router 评估脚本现在使用轻量 router-only evaluation payload，不再为每条 reference case 运行完整的下游 evidence retrieval / dynamic tools 路径。

## 核心方法

```text
Controlled Static Knowledge Refresh / Scrapy-based Update Pipeline
+ Static Knowledge / KG / GraphRAG-ready Evidence
+ Action-level GraphRAG Evidence Traceability
+ SAFE-Router / Supervisor Agent Brain
+ Dynamic REG / Event-driven Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

项目关注的问题是：在消防应急辅助决策中，规则、证据、动态状态、Supervisor routing 和安全边界的组合是否能提升风险判断、证据覆盖、安全阻断、HITL 触发、知识更新可控性、动态不确定性处理和可解释性。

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

### 2. SAFE-Router 专项评估

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py
```

需要完整 case-level 输出时再加 `--show-cases`。大样本下建议重定向到文件：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases > safe_router_eval_verbose.json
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
- [方法论与研究叙事](docs/zh-CN/02-方法论与研究叙事.md)
- [创新点与模块映射](docs/zh-CN/03-创新点与模块映射.md)
- [运行测试与下一步计划](docs/zh-CN/04-运行测试与下一步计划.md)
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

当前优先进入 SAFE-Router 大样本专项评估。如果 300 条 reference cases 暴露 failure cases，则先做 SAFE-Router 二次优化并重新冻结；之后再进入完整流程端到端量化测试，最后做模块级 ablation study。
