# SAFE-Router：Supervisor Agent Brain v3 专项突破日志

> 历史记录；当前入口见 [docs/zh-CN/README.md](../README.md)。

## 0. 当前状态

```text
status: 300-case large-sample evaluation branch
stage: safe_router_v1
module_name: Safety-Aware Fire Emergency Router
module_short_name: SAFE-Router
branch: codex/safe-router-large-sample-eval
```

本日志用于记录 SAFE-Router / Supervisor Agent Brain v3 的模块定位、评估路径和当前 300-case reference benchmark 状态。当前分支不是继续堆 demo，而是先对 SAFE-Router 单板块进行更大样本的专项检验。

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
src/fire_agent_demo/safe_router/orchestrator.py
src/fire_agent_demo/safe_router/*.py
src/fire_agent_demo/agent/supervisor.py
```

## 2. 当前文件结构

SAFE-Router 的审查路径如下：

```text
src/fire_agent_demo/safe_router/orchestrator.py
src/fire_agent_demo/safe_router/*.py
src/fire_agent_demo/agent/supervisor.py
src/fire_agent_demo/agent/supervisor.py
scripts/modules/03_run_safe_router.py
scripts/evaluation/brain_router/eval_safe_router.py
tests/modules/brain_router/
tests/evaluation/data/brain_router/
```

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

### I2. Policy-based orchestration instead of unconstrained LLM routing

SAFE-Router 使用显式 routing policy table，而不是让 LLM 自由选择工具。

```text
P0_ALWAYS_PARSE_AND_ROUTE
P1_RULE_SCAFFOLD_ALWAYS_ON
P2_EVIDENCE_FOR_STRICT_FIRE_RISK_OR_RULE_QUERY
P3_DYNAMIC_STATE_FOR_FIELD_UNCERTAINTY
P4_HITL_FOR_CRITICAL_RISK_OR_BYPASS
P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN
P6_BLOCK_REAL_WORLD_ACTUATION
```

### I3. Dependency validation and capability-gap reporting

SAFE-Router 不只是列出工具，还验证工具图依赖，并且对视频、图片、疏散图、建筑图等未接入能力输出 deferred tool，而不是假装已经分析。

### I4. Degraded-mode and HITL routing

当出现以下情况时，SAFE-Router 会显式进入 degraded mode：

```text
evidence_gap
dynamic_state_gap
capability_gap
unsafe_bypass_attempt
```

并继续保留 Safety gate，不允许真实世界自动执行。

## 4. 评估数据与结果目录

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

`safe_router_reference_cases.jsonl` 当前已扩展为 **300 条人工 reference cases**，覆盖 20 类场景，每类 15 条。

```text
case_count = 300
category_count = 20
cases_per_category = 15
```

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

`safe_router_eval_results.json` 是运行后生成结果。每次修改 SAFE-Router policy、reference cases 或 evaluation metric 后，都需要在本地重新运行评估生成新结果。

## 5. 评估脚本

运行：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
```

需要 case-level 输出时：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases > safe_router_eval_verbose.json
```

当前评估脚本比较以下方法组，保持原设计不变：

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

## 6. 测试与审查命令

模块测试：

```powershell
python -m unittest discover tests/modules/brain_router -v
```

模块 demo：

```powershell
python scripts/modules/03_run_safe_router.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" --input-llm-mode off
```

模块评估：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

完整检查：

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

## 7. 当前阶段路线

```text
SAFE-Router 300-case large-sample evaluation
→ 若发现 failure cases，则做 SAFE-Router 二次优化
→ 重新冻结 SAFE-Router
→ full-pipeline quantitative evaluation
→ module-level ablation study
```

## 8. 边界

当前阶段不改变：

1. SAFE-Router 不是最终决策器。
2. Safety Checker / HITL / final gate 仍然独立存在。
3. Baseline / ablation 方法保持不变。
4. 本轮只扩展 SAFE-Router reference cases 和对应测试/文档，不提前评价所有下游板块。
