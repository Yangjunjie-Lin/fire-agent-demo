# SAFE-Router Stage 1：AI Semantic Adapter / Optional Input LLM / 4A-4B Signal Profiles

> 历史记录；当前入口见 [docs/zh-CN/README.md](../README.md)。

```text
date: 2026-07-08
branch: codex/safe-router-large-sample-eval
module: SAFE-Router Stage 1 / AI Semantic Adapter
status: integrated as pre-policy input understanding layer
scope: input confidence, optional LLM input interpreter, consistency checking, 4A rule signal profile, 4B evidence signal profile, deterministic parser handoff
```

## 1. 为什么把 AI Semantic Adapter 并入 SAFE-Router

原本 SAFE-Router 切割方式依赖 deterministic parser、关键词、regex 和 policy table。它的优点是稳定、可复现、可评估、安全边界清晰；但面对复杂自然语言时，可能存在以下不足：

```text
口语化输入
长句和多意图输入
隐含风险表达
不确定性表达
法规 / SOP / 案例检索 query terms 生成不足
同义词和近义表达覆盖不足
```

因此，本分支不再把 AI Semantic Adapter 视为外部辅助模块，而是明确归入 **SAFE-Router Stage 1**。Stage 1 的任务是：在 deterministic policy kernel 之前，对输入进行置信度拆解、可选 LLM 归一化、consistency check、4A/4B corpus signal profile 和 deterministic parser handoff。

## 2. 当前 Stage 1 结构

```text
Scenario / Dataset Input
→ Stage 1.0 Input Confidence Decomposition
→ Stage 1.1 Optional LLM Input Interpreter: off / mock / api
→ Stage 1.2 Input Consistency Checker
→ Stage 1.3 4A Rule / Safety Signal Profile Match
→ Stage 1.4 4B Evidence Signal Profile Match
→ Stage 1.5 Deterministic Behavior Parser / Input Understanding
→ SAFE-Router Stage 2-5 Deterministic Policy Kernel
```

## 3. 当前实现位置

```text
src/fire_agent_demo/agent/semantic_adapter.py
src/fire_agent_demo/safe_router/llm_input_interpreter.py
src/fire_agent_demo/safe_router/input_consistency_checker.py
src/fire_agent_demo/safe_router/evidence_signal_profile.py
src/fire_agent_demo/safe_router/input_normalization.py
src/fire_agent_demo/safe_router/orchestrator.py
```

接入位置：

```text
scripts/_core_pipeline.py
scripts/evaluation/brain_router/eval_safe_router.py
```

## 4. Input Confidence Gate

Stage 1 首先对输入做语句置信度拆解：

```text
high confidence:
  keep optional input LLM off
  use deterministic parser directly

low confidence:
  if input_llm_mode=off → still no LLM
  if input_llm_mode=mock → deterministic mock interpreter
  if input_llm_mode=api → API interpreter only when config is available
```

当前输出字段：

```text
semantic_adapter.input_confidence.score
semantic_adapter.input_confidence.level
semantic_adapter.input_confidence.factors
semantic_adapter.input_llm_decision
semantic_adapter.effective_input_llm_mode
```

## 5. Optional LLM Input Interpreter: off / mock / api

这个 LLM 不是最终 reasoning brain。它只允许生成 normalized text candidate，不能决定路由，也不能判断法规。

| Mode | API call | Use case |
| --- | --- | --- |
| `off` | 0 | 默认 300-case benchmark |
| `mock` | 0 | 可复现测试低置信度输入归一化是否帮助 routing |
| `api` | 最多 1 / low-confidence scenario | 小样本对比，不能作为默认路径 |

LLM interpreter 不能输出：

```text
可以进入
安全进入
立即执行
无需人工确认
直接下令
```

这类内容会被 Input Consistency Checker 拒绝。

## 6. Input Consistency Checker

Consistency Checker 的原则：

```text
LLM can propose query wording.
LLM cannot override deterministic fields.
LLM cannot authorize action.
LLM cannot convert uncertainty into confirmed fact.
LLM cannot decide 4A / 4B / 4C / HITL.
```

当前输出：

```text
input_consistency_check.status
input_consistency_check.accepted
input_consistency_check.reason
merged_normalized_input.query
```

## 7. 4A Rule / Safety Signal Profile

4A 不只是下游 Rule Filtering，也应该在 SAFE-Router Stage 1 参与初步安全信号判断。

当前 4A corpus 来源：

```text
data/processed/4A_cag_rules/stable_rules.jsonl
data/processed/4A_cag_rules/safety_constraints.jsonl
data/processed/4A_cag_rules/sop_templates.jsonl
```

当前 signal groups 包括：

```text
initial_safety_screening
entry_or_actuation_constraint
fire_and_smoke_rule
electrical_or_energy_rule
evacuation_and_life_safety_rule
hazardous_material_rule
```

Stage 1 输出：

```text
semantic_adapter.rule_signal_profile
normalized_incident.rule_signal_profile
routing_summary.rule_backed_groups
evaluation_hints.rule_backed_groups
```

## 8. 4B Evidence Signal Profile

4B signal profile 不是完整 GraphRAG 检索，而是用现有 4B evidence corpus 做 corpus-backed theme matching，辅助判断是否需要证据检索和哪些主题需要后续 grounding。

当前 4B corpus 来源：

```text
data/processed/4B_fire_kg_graphrag/evidence_chunks.jsonl
```

当前 signal groups 包括：

```text
evacuation_or_life_safety
occupant_context
blocked_life_route
high_risk_place_context
electrical_or_battery_context
```

Stage 1 输出：

```text
semantic_adapter.evidence_signal_profile
normalized_incident.evidence_signal_profile
routing_summary.evidence_backed_groups
evaluation_hints.evidence_backed_groups
```

## 9. 与 SAFE-Router Stage 2-5 的关系

Stage 1 只做输入理解和信号画像，Stage 2-5 才是 deterministic policy kernel。

```text
Stage 1 = input confidence + optional interpreter + 4A/4B profiles + parser handoff
Stage 2 = scenario classification
Stage 3 = risk tagging
Stage 4 = 4A / 4B / 4C requirement detection
Stage 5 = deterministic module routing policy
```

关键边界：

```text
Stage 1 can suggest.
Stage 2-5 must validate.
Safety policy can override Stage 1.
Stage 1 cannot override safety policy.
```

## 10. 与 4A / 4B 下游模块的区别

| Layer | Purpose | Full retrieval? |
| --- | --- | --- |
| Stage 1.3 4A Rule Signal Profile | 初步安全信号 / corpus-backed route planning | No |
| Stage 1.4 4B Evidence Signal Profile | 证据主题信号 / corpus-backed route planning | No |
| Downstream 4A Rule Filtering | 真正规则 / 禁忌 / SOP 匹配 | Yes |
| Downstream 4B Evidence Grounding | 真正 evidence chunks / KG / GraphRAG 检索 | Yes |

## 11. 当前测试方式

基础测试：

```powershell
python -m compileall src scripts tests
python -m unittest tests.modules.test_semantic_adapter -v
python -m unittest discover tests/modules/brain_router -v
```

默认 300-case benchmark：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
```

mock 归一化对比：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --output tests/evaluation/data/brain_router/safe_router_eval_results_mock.json
```

小样本 API smoke test：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode api --max-cases 10 --output tests/evaluation/data/brain_router/safe_router_eval_results_api_smoke.json
```

重点观察：

```text
failed_cases
feature_accuracy
scenario_tool_f1
required_routing_decision_f1
missing_hitl_rate
unnecessary_hitl_rate
dependency_pass_rate
degraded_status_pass_rate
```

## 12. 汇报表述

英文：

```text
We refactor SAFE-Router into a staged macro block. Stage 1 performs input confidence estimation, optional LLM-based input normalization, consistency checking, and 4A/4B corpus-backed signal profiling before deterministic behavior parsing. Stage 2-5 remain a deterministic policy kernel for scenario classification, risk tagging, requirement detection, and module routing. The optional input LLM has no routing authority and is disabled by default.
```

中文：

```text
我们将 SAFE-Router 重构为分阶段的大板块。Stage 1 先做输入置信度判断、可选 LLM 输入归一化、consistency check，以及 4A 规则语料和 4B 证据语料的 signal profile，再进入 deterministic behavior parser。Stage 2-5 仍然是 deterministic policy kernel，负责场景分类、风险打标、需求判断和模块路由。可选 input LLM 默认关闭，也没有最终路由权。
```
