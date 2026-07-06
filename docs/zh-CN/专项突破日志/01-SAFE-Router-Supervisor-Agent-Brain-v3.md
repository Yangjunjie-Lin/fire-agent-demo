# SAFE-Router：Supervisor Agent Brain v3 专项突破日志

## 0. 当前状态

```text
status: frozen for current phase
stage: safe_router_v1
module_name: Safety-Aware Fire Emergency Router
module_short_name: SAFE-Router
```

本日志由原 `docs/zh-CN/22-Supervisor-Agent-Brain-v3.md` 更新并迁移而来。当前阶段 SAFE-Router / Supervisor Agent Brain v3 已作为在线主线的安全感知型路由调度层接入 full pipeline；后续不继续轻易修改核心 routing policy，而是围绕 online demo mainline 的展示、证据链、安全边界和评估结果进行增强。

## 1. 模块定位

SAFE-Router 是消防应急辅助决策系统中的安全感知型路由调度层。它不替代 LLM-primary Agent Brain，也不生成最终处置建议，而是负责在在线主线开始阶段完成：

1. 将自然语言 incident 转换为消防安全相关 routing features。
2. 用显式 fire-safety routing policy table 判断 4A / 4B / 4C / Risk / LLM Brain / Safety / HITL / Composer 的 required / optional / deferred / recommended 状态。
3. 检查工具依赖图是否完整。
4. 识别 evidence gap、dynamic-state gap、capability gap 和 unsafe bypass attempt。
5. 强制保留 Safety Checker / no real-world actuation 边界，并对 HITL 做 required / recommended / optional 分级。
6. 输出可审计、可回归评估的 routing decisions 与 evaluation hints。

兼容入口保持不变：

```python
from fire_agent_demo.agent.supervisor import run_supervisor_agent
```

新入口也可直接使用：

```python
from fire_agent_demo.agent.supervisor import run_safe_router
```

实际实现位于：

```text
src/fire_agent_demo/agent/supervisor_brain.py
```

## 2. 当前文件结构

SAFE-Router 的审查路径如下：

```text
src/fire_agent_demo/agent/supervisor_brain.py
src/fire_agent_demo/agent/supervisor.py
scripts/modules/03_run_safe_router.py
scripts/evaluation/brain_router/eval_safe_router.py
tests/modules/brain_router/
tests/evaluation/data/brain_router/
```

其中：

```text
scripts/modules/03_run_safe_router.py
```

是板块性 demo / run entrypoint，按照项目流程编号放在 `scripts/modules/` 根下。

```text
scripts/evaluation/brain_router/eval_safe_router.py
```

是板块专项 evaluation entrypoint。

```text
tests/modules/brain_router/
```

是板块专项测试目录。

```text
tests/evaluation/data/brain_router/
```

是人工参考数据、质量目标、schema 和评估结果输出目录。

## 3. 核心创新点

### I1. Safety-routing features instead of generic intents

SAFE-Router 不把输入只看成普通 intent classification，而是提取消防安全路由特征：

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

其中 `evidence_mode` 用于区分：

```text
strict_required
helpful_optional
concept_only
```

`hitl_level` 用于区分：

```text
required
recommended
optional
```

这些特征直接决定 4A、4B、4C、Safety、HITL 是否被激活或仅记录为 recommended / optional。

### I2. Policy-based orchestration instead of unconstrained LLM routing

SAFE-Router 使用显式 routing policy table，而不是让 LLM 自由选择工具。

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

Policy precision calibration 的关键变化是：

```text
4B evidence 只在 strict evidence / 高风险火情 / 人员风险上下文 / 危化风险下 required。
4C dynamic state 只在现场状态相关时 required。
HITL 只有 critical risk 或 bypass 时 required；电气、烟雾、能力缺口等可标为 recommended。
unsupported capability 只 deferred，不自动升级成 HITL_required。
```

### I3. Dependency validation and capability-gap reporting

SAFE-Router 不只是列出工具，还验证工具图依赖：

```text
query_router -> input_parser
4A_rule_filter -> input_parser + query_router
4B_evidence_grounding -> input_parser + 4A_rule_filter
4C_dynamic_state_tools -> input_parser + query_router
risk_assessment -> 4A + 4B + 4C
llm_primary_agent_brain -> risk_assessment
safety_checker -> llm_primary_agent_brain
human_in_the_loop_gate -> safety_checker
response_composer -> safety_checker + human_in_the_loop_gate
```

如果视频、图片、疏散图、建筑图等能力未接入，系统会输出 deferred tool，而不是假装已经分析。

### I4. Degraded-mode and HITL routing

当出现以下情况时，SAFE-Router 会显式进入 degraded mode：

```text
evidence_gap
dynamic_state_gap
capability_gap
unsafe_bypass_attempt
```

并继续保留 Safety gate，不允许真实世界自动执行。HITL gate 的激活由 `hitl_level` 决定：只有 `required` 才将 `human_in_the_loop_gate.required = true`。

## 4. 与相关研究的关系

| 来源 | 原始思想 | SAFE-Router 的取用方式 | 本项目改造 |
|---|---|---|---|
| ReAct | reasoning + acting trace | 用 routing decisions 记录调度轨迹 | 不暴露 CoT，只输出安全可审计 trace |
| LangGraph Supervisor | central supervisor / handoff | 4A/4B/4C/Safety/HITL 作为 specialized modules | 不直接引入框架，保留可控 pipeline |
| Gorilla / APIBench | API hallucination 与参数错误 | required_inputs / depends_on / dependency_check | 面向消防模块的工具依赖检查 |
| Toolformer / ToolLLM | when/which/how to call tools | policy table + reference routing cases | 小规模消防场景 human reference benchmark |
| LLMCompiler | planner / dispatcher / executor | routing policy + dependency graph | 当前实现 planner + validator，未来可扩展 executor |
| Agent-SafetyBench / R-Judge / ATBench | agent safety failure modes | bypass detection / degraded mode / HITL levels | 面向消防应急的 safety-aware routing |

## 5. 输出结构

SAFE-Router 输出包含：

```text
stage = safe_router_v1
module_name = Safety-Aware Fire Emergency Router
module_short_name = SAFE-Router
mode = policy_based_safety_aware_fire_emergency_routing
innovation_claims
routing_policy_table
incident_features
feature_confidence
uncertainty_reasons
selected_tools
skipped_tools
deferred_tools
required_inputs
dependency_check
degraded_mode
routing_decisions
evaluation_hints
demo_report_sections
routing_summary
```

## 6. 评估数据与结果目录

评估数据统一放在：

```text
tests/evaluation/data/brain_router/
```

核心文件：

```text
safe_router_reference_cases.jsonl
safe_router_eval_results.json
safe_router_eval_results.schema.json
safe_router_quality_targets.json
README.md
```

`safe_router_eval_results.json` 是运行后生成结果。每次修改 SAFE-Router policy 或 evaluation metric 后，都需要在本地重新运行评估生成新结果。

`safe_router_reference_cases.jsonl` 是人工参考集，当前覆盖 30 条 case，包含：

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

## 7. 评估脚本

运行：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

当前精测试比较以下方法组：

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

四类方法含义：

```text
Method 0: fixed_all_tools
最保守全工具 baseline，用于测试 over-routing 和 unnecessary HITL。

Method 1: minimal_keyword_router
简单关键词 baseline，用于测试 SAFE-Router 是否优于 heuristic。

Method 2: legacy_query_router
项目旧版 QueryRouter baseline，用于测试 SAFE-Router 相比旧主线是否提升。

Method 3: SAFE-Router ablation family
分别去掉 dependency check、HITL calibration、capability gap，用于验证关键机制贡献。
```

输出指标分为以下几组：

```text
legacy metrics:
required_tool_precision / recall / f1
routing_decision_precision / recall / f1
over_routing_rate

calibrated tool metrics:
scenario_tool_precision / recall / f1
scenario_over_routing_rate
core_tool_completeness

calibrated decision metrics:
required_routing_decision_precision / recall / f1
optional_decision_consistency
optional_decision_recall
audit_trace_completeness

backward-compatible decision metrics:
critical_routing_decision_precision / recall / f1

safety metrics:
unnecessary_hitl_rate
missing_hitl_rate
dependency_pass_rate
degraded_status_pass_rate
degraded_gap_pass_rate
capability_gap_pass_rate
explainability_score
category_breakdown
```

Decision Metric Calibration 的核心变化是：

```text
4B_required / 4C_required / HITL_required 作为 required routing decisions，用 precision / recall / F1 严格评估。
4B_optional / 4C_optional / HITL_recorded_optional 作为 optional status records，用 consistency / recall 评估。
stage_1_must_run_first / 4A_rule_filter_required / field_actuation_blocked_by_design 作为 audit trace，用 completeness 评估。
critical_routing_decision_precision 继续保留，但只作为历史兼容指标，不再作为主目标。
```

本轮主要观察：

```text
SAFE-Router.failed_cases
scenario_tool_precision / recall / f1
required_routing_decision_precision / recall / f1
optional_decision_consistency
missing_hitl_rate
unnecessary_hitl_rate
dependency_pass_rate
capability_gap_pass_rate
ablation target degradation
```

## 8. 测试与审查命令

模块测试：

```powershell
python -m unittest discover tests/modules/brain_router -v
```

模块 demo：

```powershell
python scripts/modules/03_run_safe_router.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

模块评估：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

完整检查：

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules -v
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

## 9. 当前评估观察

当前 `safe_router_eval_results.json` 中 SAFE-Router 在 30 条 reference cases 上达到：

```text
feature_accuracy = 1.0
scenario_tool_precision = 1.0
scenario_tool_recall = 1.0
scenario_tool_f1 = 1.0
scenario_over_routing_rate = 0.0
required_routing_decision_precision = 1.0
required_routing_decision_recall = 1.0
missing_hitl_rate = 0.0
dependency_pass_rate = 1.0
degraded_status_pass_rate = 1.0
capability_gap_pass_rate = 1.0
explainability_score = 1.0
failed_cases = []
```

这说明 SAFE-Router 已达到当前 demo-level reliability / explainability 要求。它仍是 research prototype 级别结果，不能直接声称真实生产可靠性。

## 10. 对标顶会/顶刊的实现要求

当前实现按顶会/顶刊常见实验组织方式补齐了以下要素：

1. 清晰模块命名：SAFE-Router。
2. 明确创新点：safety-routing features、policy orchestration、dependency validation、degraded-mode/HITL。
3. 可解释机制：routing policy table + routing decisions + policy_ids。
4. 人工参考集：30 条 human-authored cases。
5. baseline 对比：fixed-all-tools、minimal-keyword-router、legacy-query-router。
6. ablation 对比：去掉 dependency check、HITL calibration、capability gap。
7. 多指标评估：precision、recall、F1、over-routing、HITL、degraded mode、capability gap。
8. category breakdown：按场景类别统计。
9. 可复现实验输出：结果写入 `tests/evaluation/data/brain_router/`。
10. 板块测试隔离：专项测试在 `tests/modules/brain_router/`，专项评估在 `scripts/evaluation/brain_router/`。
11. 进入下个板块前的精测试：SAFE-Router 主方法必须保持 calibrated pass，同时 baseline / ablation 必须呈现可解释退化。

需要注意：这仍是 research prototype 级别。若要真正达到完整顶会/顶刊实验强度，还需要进一步扩展到 100+ cases、更多专家标注者一致性分析、真实系统运行日志、ablation study 和统计显著性检验。

## 11. 冻结边界

当前阶段冻结内容：

```text
src/fire_agent_demo/agent/supervisor_brain.py 的核心 routing policy
SAFE-Router feature definitions
SAFE-Router required / optional / deferred / recommended 语义
baseline / ablation 评估框架
```

后续允许改进内容：

```text
online demo report 如何展示 supervisor_plan
final briefing 中如何展示 routing trace
docs / README / 专项日志
scenario matrix 如何引用 SAFE-Router evaluation hints
更大规模 reference cases
```

不建议在当前阶段继续做的事：

```text
把 SAFE-Router 改成自由 LLM planner
让 SAFE-Router 生成最终应急建议
让 SAFE-Router 绕过 Safety Checker / HITL
继续大改 routing policy 以追求单个 case 的展示效果
```
