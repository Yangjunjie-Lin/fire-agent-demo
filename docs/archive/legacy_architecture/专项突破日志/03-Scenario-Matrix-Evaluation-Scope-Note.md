# Scenario Matrix Evaluation Scope Note

> 历史记录；当前入口见 [docs/zh-CN/README.md](../README.md)。

```text
date: 2026-07-06
branch: develop
scope: scenario matrix evaluation boundary
status: scope clarified; full-pipeline variant reserved for later
```

## 1. 当前补充说明

当前 `src/fire_agent_demo/evaluation/scenario_matrix.py` 主要服务于：

```text
event-driven dynamic state
uncertainty detection
HITL trigger behavior
evidence coverage
blocked action correctness
Safety Checker behavior
```

它通过 `run_event_triggered_agent_demo()` 将动态状态 snapshots 转换为事件候选，再进入 agent brain 和 Safety Checker 评估链路。

## 2. 当前不应过度声明

当前 scenario matrix evaluation 还不等同于完整 online mainline evaluation。它暂时不应被描述为已经完整覆盖：

```text
SAFE-Router full supervisor trace
LLM-primary constrained reasoning
HITL final gate response composition
Final Gated Briefing display quality
Online Demo Report structure
```

这些内容应在后续单独增加 full-pipeline evaluation variant。

## 3. 建议后续变体

后续可以新增：

```text
full_pipeline_safe_router_scenario_matrix
```

该变体应直接复用 `scripts/_core_pipeline.py::run_full_pipeline()`，并检查：

```text
supervisor_plan.stage = safe_router_v1
selected_tools / deferred_tools / skipped_tools / routing_decisions
matched_rule_count
evidence_bundle_count
blocked_action_count
missing_confirmation_count
safety_status
hitl_status
final_status
final_response_allowed
```

## 4. 与当前阶段的关系

当前阶段先完成结构补充和范围声明即可，不需要立即重写 scenario matrix evaluation。完整 SAFE-Router-enabled scenario matrix 可放到后续 evaluation / ablation 专项增强中处理。
