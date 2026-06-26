# Agent 流程

## 组件

```text
Scenario Parser
  -> Behavior pipeline
  -> Agent Brain
  -> Response Composer
  -> Safety Checker
  -> Human-in-the-loop
  -> Final Response Composer
```

## Scenario Parser

Scenario Parser 抽取结构化 incident 信息，例如建筑、楼层、区域、火灾类型、烟雾等级、被困人员、通道堵塞和请求动作。

## Behavior Pipeline

Behavior pipeline 组合：

- Query Router
- Risk Assessor
- 4A 稳定规则匹配
- 4B 证据检索
- 4C 动态工具调用

它为后续 Agent 推理生成结构化上下文。

## Agent Brain

Agent Brain 会把证据和动态状态组织成：

- 候选辅助行动
- 禁止行动
- 必须保留的安全约束
- 待人工确认项
- 不确定性和过期数据提醒

## Response Composer

Response Composer 会在最终安全门控前，把中间结果整理成面向指挥员的辅助 briefing。

## Safety Checker

Safety Checker 校验候选行动是否违反硬性安全边界，包括堵塞通道、电气火灾约束、过期动态状态、人员被困和缺失防护条件检查等。

## Human-in-the-loop

Human-in-the-loop 控制最终响应是否允许生成。高风险场景会在必要确认完成前保持阻断。

重要状态：

```text
awaiting_human_confirmation
human_confirmed
rejected_or_needs_revision
```

## Final Response Composer

Final Response Composer 只会在 Safety Checker 和 Human-in-the-loop 允许后生成最终辅助响应。

重要最终状态：

```text
final_assistive_response_ready
blocked_by_human_review
blocked_by_safety_checker
```

即使最终响应已经生成：

```text
real_world_execution_allowed: False
```
