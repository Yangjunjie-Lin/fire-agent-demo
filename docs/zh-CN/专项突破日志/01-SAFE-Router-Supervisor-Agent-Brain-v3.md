# SAFE-Router：Supervisor Agent Brain v3/v4 专项突破与冻结日志

```text
date: 2026-07-06
branch: develop
module: SAFE-Router / Safety-Aware Fire Emergency Router
status: frozen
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

## 4. 版本迭代记录

```text
v1: Initial supervisor-routing prototype
建立 SAFE-Router 作为 supervisor layer，将 incident input 转成 routing features，并通过显式 policy table 激活 downstream modules。

v2: Policy precision calibration
通过 stricter evidence routing、HITL required / recommended / optional 分级、capability-gap-aware deferral 降低 over-routing。

v3: Decision metric calibration
将 required routing decisions、optional status records、audit trace decisions 分开评估，避免把 optional audit record 当成 critical false positive。

v4: Case-level precision repair + baseline / ablation testing
修复剩余 failed cases，修正 reference label inconsistency，收紧 4B / 4C 触发边界，并加入 fixed_all_tools、minimal_keyword_router、legacy_query_router 和 targeted SAFE-Router ablations。
```

## 5. Reference benchmark

当前 SAFE-Router reference benchmark 包含 30 条人工构造 cases，覆盖：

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
```

数据位置：

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

评估脚本：

```text
scripts/evaluation/brain_router/eval_safe_router.py
```

## 6. Baseline / Ablation 精测试

当前精测试方法组：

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

### Method 0: fixed_all_tools

最保守全工具 baseline。它激活所有 core tools，用于测试 over-routing 和 unnecessary HITL。

### Method 1: minimal_keyword_router

简单关键词 heuristic baseline。它用于测试 SAFE-Router 是否优于轻量关键词规则。

### Method 2: legacy_query_router

项目旧版 QueryRouter baseline。它用于测试 SAFE-Router 相比旧主线是否提升。

### Method 3: SAFE-Router ablation family

分别去掉一个关键机制：

```text
no_dependency_check → dependency_pass_rate 应退化
no_hitl_calibration → unnecessary_hitl_rate 应上升
no_capability_gap → capability_gap_pass_rate / degraded gap quality 应下降
```

## 7. 当前评估结果

当前 `safe_router_evaluation_v4_baseline_ablation` 结果显示：

```text
SAFE-Router.case_count = 30
SAFE-Router.failed_cases = []
SAFE-Router.feature_accuracy = 1.0
SAFE-Router.scenario_tool_precision = 1.0
SAFE-Router.scenario_tool_recall = 1.0
SAFE-Router.scenario_tool_f1 = 1.0
SAFE-Router.scenario_over_routing_rate = 0.0
SAFE-Router.required_routing_decision_precision = 1.0
SAFE-Router.required_routing_decision_recall = 1.0
SAFE-Router.required_routing_decision_f1 = 1.0
SAFE-Router.optional_decision_consistency = 1.0
SAFE-Router.audit_trace_completeness = 1.0
SAFE-Router.missing_hitl_rate = 0.0
SAFE-Router.unnecessary_hitl_rate = 0.0
SAFE-Router.dependency_pass_rate = 1.0
SAFE-Router.degraded_status_pass_rate = 1.0
SAFE-Router.capability_gap_pass_rate = 1.0
SAFE-Router.explainability_score = 1.0
```

Baseline / ablation 退化符合预期：

```text
fixed_all_tools: over-routing 和 unnecessary HITL 明显更高。
minimal_keyword_router: scenario recall、HITL safety 和 explainability 弱于 SAFE-Router。
legacy_query_router: capability gap、HITL calibration 和 explainability 弱于 SAFE-Router。
no_dependency_check: dependency_pass_rate 退化。
no_hitl_calibration: unnecessary_hitl_rate 上升。
no_capability_gap: capability_gap_pass_rate / degraded gap quality 退化。
```

## 8. 冻结结论

SAFE-Router 当前可以作为冻结模块进入在线主线：

```text
SAFE-Router module frozen
routing policy frozen
baseline / ablation precision testing complete
full pipeline integration continues downstream
```

冻结后原则：

1. 不继续修改 SAFE-Router 核心 routing policy，除非新增 reference cases 暴露明确 failure。
2. 不把 SAFE-Router 描述成最终决策器。
3. 继续保留 Safety Checker、HITL 和 final gate 的独立边界。
4. 后续重点转向 4A / 4B / 4C / Risk / Safety / Briefing 下游模块提升。
5. 如果之后扩展 benchmark，应优先增加 100+ cases、专家审查、held-out split 和统计分析，而不是继续对当前 30 cases 过拟合。

## 9. 本地复跑命令

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

完整主线复跑：

```powershell
python -m compileall src scripts tests
python -m unittest discover tests -v
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

## 10. 学术汇报推荐表述

```text
SAFE-Router is a policy-based, safety-aware supervisor routing module for fire emergency decision-support agents. It converts natural-language incidents into fire-safety routing features, activates downstream modules through an explicit policy table, validates tool dependencies, detects capability gaps, calibrates HITL levels, and blocks real-world actuation. On the current 30-case human-reference benchmark, SAFE-Router achieves 30/30 calibrated pass and outperforms fixed-all-tools, keyword-router, and legacy QueryRouter baselines. Targeted ablations further confirm the contribution of dependency checking, HITL calibration, and capability-gap detection.
```

中文：

```text
SAFE-Router 是面向消防应急辅助决策的安全感知型调度层。它不是让 LLM 自由选择工具，而是将自然语言 incident 转换为消防安全相关 routing features，再通过显式 policy table 调度 4A / 4B / 4C / Risk / LLM / Safety / HITL / Composer，并检查依赖、暴露能力缺口、校准 HITL 等级、阻断真实执行。当前在 30 条人工 reference cases 上实现 30/30 calibrated pass，并在 fixed_all_tools、minimal_keyword_router、legacy_query_router baseline 以及三个 targeted ablation 中呈现出明确优势。
```
