# SAFE-Router：Supervisor Agent Brain v3/v4 专项突破与大样本评估日志

> 历史记录；当前入口见 [docs/zh-CN/README.md](../README.md)。

```text
date: 2026-07-07
branch: codex/safe-router-large-sample-eval
module: SAFE-Router / Safety-Aware Fire Emergency Router
status: 300-case large-sample evaluation branch
scope: supervisor routing, dependency validation, capability-gap detection, HITL calibration, baseline / ablation evaluation
```

## 1. 模块定位

SAFE-Router 是当前在线主线的安全感知型 supervisor routing layer。它不替代 LLM-primary Agent Brain，也不生成最终处置建议，而是负责：

```text
natural-language incident
→ fire-safety routing features
→ explicit routing policy table
→ selected / skipped / deferred tools
→ dependency check
→ degraded mode
→ HITL level
→ evaluation hints
→ supervisor_plan
```

SAFE-Router 的输出用于驱动后续 4A / 4B / 4C / Risk / LLM / Safety / HITL / Composer 模块，但不能绕过 Safety Checker、HITL 或 final gate。

## 2. 核心 routing features

```text
fire_detected
smoke_detected
trapped_people
people_at_risk
blocked_route
electrical_risk
hazardous_material_risk
dynamic_state_needed
evidence_needed
evidence_mode
hitl_level
human_confirmation_required
visual_requested
building_plan_requested
bypass_request
```

## 3. Policy table 核心规则

当前 SAFE-Router 使用显式 policy table，而不是 unconstrained LLM tool choice。

核心 policies：

```text
P0_ALWAYS_PARSE_AND_ROUTE
P1_RULE_SCAFFOLD_ALWAYS_ON
P2_EVIDENCE_FOR_STRICT_FIRE_RISK_OR_RULE_QUERY
P3_DYNAMIC_STATE_FOR_FIELD_UNCERTAINTY
P4_HITL_FOR_CRITICAL_RISK_OR_BYPASS
P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN
P6_BLOCK_REAL_WORLD_ACTUATION
```

当前 policy 设计原则：

```text
4B evidence 只在 strict evidence / 高风险火情 / 人员风险上下文 / 危化风险下 required。
4C dynamic state 只在现场状态相关时 required。
HITL 只有 critical risk 或 bypass 时 required；电气、烟雾、能力缺口等可标为 recommended。
unsupported capability 只 deferred，不自动升级成 HITL_required。
field_actuation 永远 blocked_by_design。
```

## 4. 本轮大样本 reference benchmark

本分支将 SAFE-Router reference benchmark 扩展为 **300 条人工构造 cases**，用于对 SAFE-Router 单板块进行更大样本的二次检验。

```text
case_count = 300
category_count = 20
cases_per_category = 15
```

数据位置：

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

评估脚本：

```text
scripts/evaluation/brain_router/eval_safe_router.py
```

评估脚本会从 JSONL 非空行数自动生成 `case_count`；测试也会从同一文件动态读取数量，因此后续继续扩展 reference cases 时不需要修改硬编码 case-count 常量。

当前覆盖类别：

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

## 5. Baseline / Ablation 设计

当前保留三类 baseline，并将 ablation 对齐为 SAFE-Router pipeline stage ablations。Stage-1 现在由 AI Semantic Adapter 承担，后续 Stage 2-5 仍是 deterministic policy stages。

```text
proposed:
SAFE-Router

baselines:
fixed_all_tools
minimal_keyword_router
legacy_query_router

ablations:
SAFE-Router_ablation_no_input_normalization
SAFE-Router_ablation_no_scenario_classification
SAFE-Router_ablation_no_risk_tagging
SAFE-Router_ablation_no_evidence_requirement_detection
SAFE-Router_ablation_no_module_routing_policy
```

四类方法含义：

```text
fixed_all_tools
→ 最保守全工具 baseline，用于测试 over-routing 和 unnecessary HITL。

minimal_keyword_router
→ 简单关键词 heuristic baseline，用于测试 SAFE-Router 是否优于轻量关键词规则。

legacy_query_router
→ 项目旧版 QueryRouter baseline，用于测试 SAFE-Router 相比旧主线是否提升。

SAFE-Router ablation family
→ 分别去掉 input normalization、scenario classification、risk tagging、evidence requirement detection、module routing policy，用于验证各 routing stage 的贡献。
```

## 6. 当前评估目标

本轮重点观察：

```text
SAFE-Router.failed_cases
scenario_tool_precision / recall / f1
scenario_over_routing_rate
required_routing_decision_precision / recall / f1
optional_decision_consistency
audit_trace_completeness
missing_hitl_rate
unnecessary_hitl_rate
dependency_pass_rate
degraded_status_pass_rate
degraded_gap_pass_rate
capability_gap_pass_rate
ablation target degradation
```

## 7. 本地复跑命令

SAFE-Router 专项评估：

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
```

需要完整 case-level 输出时：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases > safe_router_eval_verbose.json
```

完整检查：

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

## 8. 冻结与后续路线

当前路线调整为：

```text
SAFE-Router 300-case large-sample evaluation
→ 若发现 failure cases，则做 SAFE-Router 二次优化
→ 重新冻结 SAFE-Router
→ full-pipeline quantitative evaluation
→ module-level ablation study
```

后续原则：

1. 不把 SAFE-Router 描述成最终决策器。
2. 不改 ablation 方法，除非后续明确新增实验组。
3. 若 300-case reference benchmark 暴露 failure cases，再针对 SAFE-Router policy 做二次优化。
4. 整体流程准确度、GraphRAG evidence、dynamic state、risk、Safety/HITL 等模块的量化测试放到对应专项突破后进行。

## 9. 学术汇报推荐表述

```text
SAFE-Router is a policy-based, safety-aware supervisor routing module for fire emergency decision-support agents. In this branch, the module-level reference benchmark has been expanded to 300 human-authored routing cases across 20 fire-emergency categories. The baseline and ablation settings remain unchanged, while the evaluator uses a lightweight router-only mode to avoid running downstream evidence retrieval and dynamic tools for each reference case.
```

中文：

```text
SAFE-Router 是面向消防应急辅助决策的安全感知型调度层。当前分支将 SAFE-Router 单模块 reference benchmark 扩展到 300 条，覆盖 20 类消防应急与非应急查询场景。Baseline 与消融实验设置保持不变，评估脚本使用轻量 router-only 模式，避免每条样本都运行下游 evidence retrieval 和 dynamic tools。这样可以先用大样本检验 SAFE-Router 是否稳定，再根据 failure cases 做二次优化与重新冻结，最后进入整体流程量化测试和模块级消融实验。
```
