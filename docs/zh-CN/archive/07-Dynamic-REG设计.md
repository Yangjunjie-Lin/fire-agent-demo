# Dynamic REG 设计

## 1. 定义

Dynamic REG 是 **Dynamic Rule-Evidence-State Fusion Framework** 的形式化表达。

在本项目中，Dynamic REG 不是单一数据库，也不是普通 RAG 索引，而是一个面向消防应急场景的动态规则-证据-状态融合结构：

```text
Dynamic REG = Static Rule/Evidence Graph
            + Dynamic Fireground State Graph
            + Event Log
            + Risk / Hazard / Uncertainty / Confirmation Metadata
```

其中：

- **Static Rule/Evidence Graph** 保存法规、SOP、案例、证据 chunk、KG triple 与 graph path。
- **Dynamic Fireground State Graph** 保存现场动态状态，例如路线、设备、传感器、资源、occupancy。
- **Event Log** 保存 threshold-triggered event candidates，例如温度超阈值、浓烟、路线堵塞、设备故障、疑似/确认被困。
- **Metadata** 保存风险、危险、不确定性、人工确认和安全门控信息。

Dynamic REG 的目标是让消防应急辅助决策过程更加可解释、可追踪、可测试和可维护。

## 2. 为什么不是普通 RAG

普通 RAG 主要解决：

```text
用户问题 -> 文档检索 -> LLM 生成回答
```

Dynamic REG 解决的是：

```text
法规规则 + 证据检索 + 动态现场状态 + 事件触发 + 安全检查 + 人工确认
```

它不仅关心“检索到什么证据”，还关心：

- 当前现场状态是否可靠；
- 哪些状态是已知危险；
- 哪些状态是不确定或过期；
- 哪些行为必须被阻断；
- 哪些信息必须由人确认；
- 当前结果是否可以进入辅助响应生成。

## 3. 节点类型

### 3.1 Rule Node

Rule Node 表示稳定规则、法规条款、SOP 约束或安全禁忌。

典型字段：

```text
rule_id
title
rule_type
priority
source_id
source_chunk_id
text
applicable_conditions
prohibited_or_required_actions
```

示例：

```text
SAFETY_0086: 疏散通道、安全出口、消防车通道不得占用、堵塞、封闭。
```

Rule Node 主要进入 CAG / stable rule constraints、Agent Brain candidate action generation、blocked action generation 和 Safety Checker required gate validation。

### 3.2 Evidence Node

Evidence Node 表示可追溯证据，例如法规 chunk、案例 chunk、SOP chunk 或 KG / GraphRAG 检索结果。

典型字段：

```text
chunk_id
source_id
source_type
title
page_start
page_end
text
matched_triples
graph_paths
retrieval_score
```

Evidence Node 的作用是提供 explainability 和 traceability。

### 3.3 State Node

State Node 表示动态火场状态。

典型类别：

```text
RouteState
SensorState
EquipmentState
ResourceState
OccupancyState
```

典型字段：

```text
state_id
state_type
status
confidence
updated_at
ttl_seconds
is_stale
source
```

示例：

```text
east_evacuation_route.status = blocked
smoke_exhaust_system.status = unknown
occupant_zone_3F_east.status = possible
```

State Node 是 Dynamic REG 中最容易变化的部分，不能被当作长期稳定规则使用。

### 3.4 Event Node

Event Node 表示由阈值、变化率或多源异常触发的事件候选。

典型字段：

```text
event_id
event_type
severity
source_entities
trigger_reason
timestamp
requires_agent_rerun
requires_human_confirmation
```

示例：

```text
temperature_spike_event
rapid_temperature_rise_event
high_smoke_event
equipment_failure_event
route_blocked_event
possible_life_safety_event
confirmed_life_safety_event
suspected_fire_incident_event
```

注意：event severity 是事件触发严重性，不等于最终 risk_score。

### 3.5 Confirmation Node

Confirmation Node 表示需要人工确认的缺失信息或安全门控。

典型字段：

```text
confirmation_id
priority
question
reason
source_layer
status
resolved_by
resolved_at
```

当前分层：

```text
Agent Brain missing_confirmations
= 细粒度信息缺口，例如 trapped people、power isolation、
  stale route refresh、unknown equipment check。

Safety Checker required_confirmations
= policy-level confirmation，例如 critical risk gate、
  low confidence gate、uncertainty gate。
```

Confirmation Node 只表示“需要确认”，不等于已经授权执行。

## 4. Metadata 分类

### 4.1 hazard_flags

`hazard_flags` 表示**已知危险状态**。

示例：

```text
route_status_blocked
equipment_status_failed
high_smoke_detected
```

这些状态已经被检测到或明确报告，属于风险来源，但不是“不确定性”。

### 4.2 uncertainty_flags

`uncertainty_flags` 表示**不确定、过期或未确认状态**。

示例：

```text
route_status_stale
sensor_status_stale
equipment_status_unknown
occupancy_possible_not_confirmed
confirmed_occupancy_stale_requires_verification
```

这些状态会降低 confidence，并可能触发 human-in-the-loop。

### 4.3 all_risk_signals

为了兼容展示和旧 demo，系统保留：

```text
all_risk_signals = hazard_flags + uncertainty_flags
```

展示层可以使用 `all_risk_signals`，安全逻辑应区分 hazard 与 uncertainty。

## 5. 与五阶段 pipeline 的关系

```text
1. Risk & Confidence Assessment
2. Agent Brain integration
3. Safety Checker policy
4. Threshold-triggered Event Simulation
5. Scenario Matrix + Evaluation
```

Dynamic REG 是上述链路的统一抽象。

## 6. 安全检查边界

Safety Checker 的职责是：

```text
检查候选行动是否违反安全约束；
检查是否缺少必要 blocked action；
检查是否需要人工确认；
判断是否可以进入辅助响应生成，或需要回到 Agent Brain revision。
```

Safety Checker 不等于真实现场指挥系统。

更准确的表达是：

```text
Safety Checker provides safety screening and decision-support gating.
Real-world execution depends on authorized human command, operational procedures,
training, and external execution systems.
```

因此，当前研究原型应表达为：

```text
Safety Checker 本身不授权执行；
它只判断当前辅助响应是否通过安全检查、需要人工确认，还是需要 revision。
```

## 7. 状态语义

```text
pass:
    没有发现明显安全结构问题，可以进入辅助响应生成。

pass_with_warnings:
    存在非阻断性警告，可以进入辅助响应生成，但应展示 warning。

pass_with_human_confirmation:
    没有发现必须重写的结构性错误，但存在高风险、低置信度、
    不确定性或待确认项。必须进入 Human-in-the-loop。

requires_revision:
    发现结构性安全问题，例如候选行动依赖 blocked route，
    或缺少关键安全门控。必须回到 Agent Brain / policy revision。
```
