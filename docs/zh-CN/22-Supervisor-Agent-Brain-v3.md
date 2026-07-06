# Supervisor Agent Brain v3 / 路由调度专项提升

## 1. 目标

本阶段把 Supervisor Agent 从普通工具调度 trace 升级为可独立评估的 Supervisor Brain。它不替代 LLM-primary Agent Brain，也不生成最终处置建议，而是负责：

1. 识别 incident features。
2. 根据显式 routing policy table 判断 4A / 4B / 4C / Risk / LLM Brain / Safety / HITL / Composer 是否 required 或 optional。
3. 检查工具依赖是否完整。
4. 识别 capability gap 与 degraded mode。
5. 输出可审计的 routing decisions 和 evaluation hints。

当前入口保持不变：

```python
from fire_agent_demo.agent.supervisor import run_supervisor_agent
```

实际实现位于：

```text
src/fire_agent_demo/agent/supervisor_brain.py
```

## 2. 设计参考

### ReAct

ReAct 的核心是把 reasoning 与 acting 交替组织成可解释轨迹。项目中不暴露完整 chain-of-thought，而是借鉴其 Observation -> Decision -> Tool -> Result 的结构化 trace 思路。对应实现为：

```text
incident_features -> routing_decisions -> selected_tools -> dependency_check
```

### LangGraph Supervisor / hierarchical supervisor pattern

LangGraph Supervisor 的思想是由 central supervisor 进行 task delegation。本项目没有直接引入框架，而是将 4A、4B、4C、Risk、LLM Brain、Safety、HITL 和 Composer 作为 specialized modules，由 Supervisor Brain 进行调度。

### Gorilla / APIBench

Gorilla 强调 LLM 调用 API 时容易出现参数错误和 API hallucination。因此本项目加入：

```text
required_inputs
depends_on
dependency_check
missing_dependencies
```

### Toolformer / ToolLLM

Toolformer 和 ToolLLM 的核心启发是：工具使用不仅要判断调用哪个工具，还要判断何时调用、传入什么参数、如何使用结果。本项目将其简化为 policy-based routing 与人工参考集评估。

### Agent-SafetyBench / R-Judge / ATBench

这些 agent safety benchmark 说明 agent 风险不只在最终回答中，也会在工具调用、多阶段轨迹和安全意识不足中出现。因此本项目将 Supervisor 评估拆成：

```text
feature detection
tool selection
dependency correctness
safety routing
degraded mode
explainability
```

## 3. v3 输出结构

Supervisor v3 输出包含：

```text
stage = supervisor_agent_v3
mode = policy_based_supervisor_brain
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

## 4. 人工参考评估数据

评估数据位于：

```text
data/examples/supervisor_routing_cases.jsonl
```

每条 case 包含：

```json
{
  "case_id": "SUP_FIRE_TRAPPED_001",
  "category": "fire_people_risk",
  "scenario": "购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
  "expected_features": {},
  "expected_required_tools": [],
  "expected_deferred_tools": [],
  "expected_routing_decisions": [],
  "expected_dependency_status": "passed",
  "notes": "人工参考说明"
}
```

这个文件是人工参考集，不是运行时随机样例。之后每次改 Supervisor routing policy，都可以用它做回归评估。

## 5. 评估脚本

运行：

```powershell
python scripts/evaluation/02_eval_supervisor_routing.py
```

输出 summary 指标：

```text
feature_accuracy
required_tool_recall
deferred_tool_recall
routing_decision_recall
dependency_pass_rate
explainability_score
failed_cases
```

如需查看逐条 case：

```powershell
python scripts/evaluation/02_eval_supervisor_routing.py --show-cases
```

## 6. 单元测试

运行：

```powershell
python -m unittest tests/modules/test_supervisor_agent.py -v
python -m unittest tests/modules/test_module_contracts.py -v
```

推荐完整检查：

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules -v
python scripts/evaluation/02_eval_supervisor_routing.py --show-cases
```

## 7. 当前阶段完成标准

Supervisor Agent Brain v3 的完成标准：

1. `run_supervisor_agent()` 保持兼容。
2. 输出 `supervisor_agent_v3`。
3. 有显式 routing policy table。
4. 有 feature confidence 与 uncertainty reasons。
5. 每个 selected tool 有 required/optional、reason、depends_on、policy_ids。
6. 有 dependency_check。
7. 有 degraded_mode。
8. 有 JSONL 人工参考集。
9. 有独立 evaluation script。
10. 有单元测试覆盖 v3 schema。

完成后，Supervisor 板块可以作为一个独立可解释、可测试、可回归的模块，再进入下一阶段 Input Understanding 专项。
