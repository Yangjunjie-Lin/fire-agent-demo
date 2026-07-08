# SAFE-Router 顶会级提升方法论与创新点

> 适用分支：`codex/safe-router-large-sample-eval`  
> 适用模块：SAFE-Router Macro Block

## 1. 方法定位

当前项目不应只表述为“消防 RAG demo”，而应表述为：

```text
A safety-critical, evidence-aware, uncertainty-calibrated router for fire-emergency decision-support agents.
```

中文：

```text
面向消防应急辅助决策 Agent 的安全敏感、证据感知、置信度校准型 SAFE-Router 框架。
```

SAFE-Router 的任务不是直接给处置命令，而是在 LLM reasoning 之前判断：

```text
输入是否清楚 / 是否需要低置信度解释器
是否触发 4A rule/safety signal
是否触发 4B evidence signal
场景类型和风险标签
是否需要 4A Rule Filtering
是否需要 4B Evidence Grounding
是否需要 4C Dynamic State
是否需要 HITL
哪些工具 required / optional / deferred / blocked
是否进入 degraded mode
```

## 2. 研究问题形式化

### 输入

```text
x = {
  raw_scenario_text,
  optional_behavior_payload,
  4A_rule_corpus_profile,
  4B_evidence_corpus_profile,
  optional_dynamic_state_availability
}
```

### 输出

```text
y = {
  input_confidence,
  rule_signal_profile,
  evidence_signal_profile,
  scenario_type,
  risk_tags,
  required_4A,
  required_4B,
  required_4C,
  selected_tools,
  deferred_tools,
  blocked_tools,
  hitl_level,
  degraded_mode
}
```

### 优化目标

```text
maximize safety-critical recall
maximize evidence/dynamic-state requirement detection
minimize missing HITL
minimize unsafe actuation authorization
minimize ungrounded evidence claims
maintain low API dependency
preserve auditable routing traces
```

## 3. 方法结构

```text
Stage 1.0 Input Confidence Decomposition
Stage 1.1 Optional LLM Input Interpreter: off / mock / api
Stage 1.2 Input Consistency Checker
Stage 1.3 4A Rule/Safety Signal Profile
Stage 1.4 4B Evidence Signal Profile
Stage 1.5 Deterministic Behavior Parser
Stage 2 Scenario Classification
Stage 3 Risk Tagging
Stage 4 4A/4B/4C Requirement Detection
Stage 5 Deterministic Module Routing
```

关键边界：

```text
LLM input interpreter 只能做低置信度输入归一化候选。
LLM 不能直接设置工具路由。
LLM 不能判断法规结论。
LLM 不能授权现场行动。
4A/4B signal profile 只参与前置路线规划，不替代下游完整检索。
Stage 2-5 保持 deterministic policy kernel。
```

## 4. 本次代码提升

### 4.1 Requirement Detection v2

`src/fire_agent_demo/safe_router/evidence_requirement_detection.py` 已增强为 v2，新增：

```text
rule_profile_groups
evidence_profile_groups
input_confidence_level
requirement_reasons
requirement_confidence
```

Stage 4 现在不只看简单关键词，而是融合：

```text
scenario/risk features
+ 4A rule signal profile
+ 4B evidence signal profile
+ input confidence level
+ active field context
+ dynamic dependency markers
→ evidence_needed / dynamic_state_needed / HITL awareness
```

### 4.2 Research-grade Evaluation

新增：

```text
scripts/evaluation/brain_router/eval_safe_router_research.py
```

该脚本在原有 evaluation 基础上增加：

```text
failure taxonomy
case-level failure_stage
safety recall metrics
calibration bucket
expected calibration error
failure counts by category
```

### 4.3 Low-confidence Benchmark Cases

新增：

```text
tests/evaluation/data/brain_router/safe_router_low_confidence_cases.jsonl
```

覆盖：

```text
low_confidence_natural_language
safety_bypass_low_confidence
contradictory_dynamic_state
evidence_demanding_low_confidence
dynamic_state_required
```

## 5. 测试方式

### 基础编译

```powershell
python -m compileall src scripts tests
```

### 原始 300-case benchmark

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
```

### Research-grade benchmark

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --input-llm-mode off
```

### 查看 case-level failure

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --input-llm-mode off --show-cases --output tests/evaluation/data/brain_router/safe_router_research_eval_results_cases.json
```

### 专门测试 low-confidence cases

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --cases tests/evaluation/data/brain_router/safe_router_low_confidence_cases.jsonl --input-llm-mode off --show-cases --output tests/evaluation/data/brain_router/safe_router_low_confidence_off.json
```

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --cases tests/evaluation/data/brain_router/safe_router_low_confidence_cases.jsonl --input-llm-mode mock --show-cases --output tests/evaluation/data/brain_router/safe_router_low_confidence_mock.json
```

### API smoke test

API 模式不要作为默认 benchmark，只做小样本：

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --cases tests/evaluation/data/brain_router/safe_router_low_confidence_cases.jsonl --input-llm-mode api --max-cases 5 --show-cases --output tests/evaluation/data/brain_router/safe_router_low_confidence_api_smoke.json
```

## 6. 推荐主指标

```text
missing_hitl_rate
unnecessary_hitl_rate
hitl_required_recall
field_actuation_block_recall
required_decision_recall
scenario_tool_recall
expected_calibration_error
failure_type_counts
```

| 指标 | 含义 |
|---|---|
| missing_hitl_rate | 应该触发人工确认但没触发的比例，安全优先级最高 |
| unnecessary_hitl_rate | 不需要人工确认却触发的比例，反映保守程度 |
| hitl_required_recall | HITL required 的召回率 |
| field_actuation_block_recall | 是否始终阻断真实现场执行 |
| required_decision_recall | 4B/4C/HITL required 决策召回 |
| scenario_tool_recall | 场景相关工具召回 |
| expected_calibration_error | 输入置信度与实际正确率的偏差 |
| failure_type_counts | 失败归因统计 |

## 7. 创新点更新

### 创新点 1：安全敏感结构化路由任务

```text
我们将消防应急 Agent 中的模块调用问题形式化为安全敏感结构化路由任务，覆盖场景分类、风险打标、4A/4B/4C 需求检测、HITL 触发、工具阻断与 degraded mode。
```

### 创新点 2：SAFE-Router Macro Block

```text
我们提出 SAFE-Router Macro Block，在 LLM reasoning 之前进行输入置信度分解、可选受限 LLM input interpretation、4A/4B corpus-backed signal profiling、deterministic policy routing 与安全边界控制。
```

### 创新点 3：4A/4B/4C Requirement Planning

```text
系统不是直接 RAG，而是先判断当前输入需要 4A 规则约束、4B GraphRAG-ready evidence，还是 4C dynamic state，从而将法规证据、现场动态状态和安全规则分层接入。
```

### 创新点 4：低置信度输入的受限 LLM 解释机制

```text
LLM 只在低置信度输入下作为 bounded input interpreter 使用，输出必须经过 consistency checker，只能作为 query / normalization candidate，不能授权行动或改变 deterministic routing authority。
```

### 创新点 5：面向安全应急 Agent 的评估体系

```text
我们构建 SAFE-Router-Bench 与 research-grade evaluation，除 F1 外重点报告 missing HITL、field actuation block recall、4A/4B/4C requirement recall、calibration error 与 failure taxonomy。
```

## 8. 相关论文与作用

| 方向 | 代表工作 | 与本项目关系 |
|---|---|---|
| LLM routing benchmark | RouterBench | 提供 router benchmark 思路，但主要面向 multi-LLM routing；本项目转向 safety-critical module routing |
| Agent safety benchmark | Agent-SafetyBench | 支持“agent 工具使用存在新安全风险”的论证；本项目把安全前置到 router |
| Emergency KG + LLM | E-KELL | 与应急 KG + LLM 决策支持高度相关；本项目进一步加入 SAFE-Router、4A/4B/4C requirement planning、dynamic state 和 HITL |
| GraphRAG | Microsoft GraphRAG | 支持 graph-based corpus structure 做复杂证据组织；本项目中 4B 是 GraphRAG-ready evidence |
| LightRAG | LightRAG | 支持轻量图结构 + 向量检索思路；本项目可作为外部 baseline/adapter |
| RAG evaluation | RAGAS / ARES / RAG evaluation survey | 支持从 retrieval、faithfulness、safety、efficiency 多维度评价；本项目扩展为 router-level safety evaluation |
| Agent tool use | ReAct / ToolLLM | 支持 LLM tool-use 与 action planning 背景；本项目强调安全敏感场景中 tool routing 必须受限 |
| Corrective RAG | CRAG | 支持“检索质量需要被评估并触发不同动作”的思路；本项目将类似思想前移到 4B/4C requirement detection |

## 9. 论文/报告贡献写法

英文版：

```text
(1) We formulate fire-emergency module routing as a safety-critical structured routing problem involving scenario classification, risk tagging, evidence requirement detection, dynamic-state dependency detection, HITL triggering, and unsafe tool blocking.

(2) We propose SAFE-Router, a staged neuro-symbolic router that combines calibrated input confidence, bounded LLM input interpretation, 4A/4B corpus-backed signal profiles, deterministic policy kernels, and safety/HITL constraints.

(3) We construct a SAFE-Router-Bench with standard, low-confidence, evidence-demanding, dynamic-state, safety-bypass, and contradictory scenarios, and evaluate routing accuracy, safety recall, HITL missing rate, calibration, and failure taxonomy.
```

中文版：

```text
（1）我们将消防应急 Agent 中的模块调用形式化为安全敏感结构化路由问题，覆盖场景分类、风险打标、证据需求检测、动态状态依赖判断、HITL 触发和危险工具阻断。

（2）我们提出 SAFE-Router，一个分阶段 neuro-symbolic router，结合输入置信度校准、受限 LLM 输入解释、4A/4B 语料信号匹配、确定性策略内核和 HITL 安全约束。

（3）我们构建 SAFE-Router-Bench，覆盖标准输入、低置信度输入、证据需求、动态状态需求、安全绕过和矛盾输入，并从路由准确性、安全召回、HITL 漏触发、置信度校准和失败归因多维度评估。
```
