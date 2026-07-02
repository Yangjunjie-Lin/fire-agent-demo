# 在线辅助决策流程

本文描述当前 research prototype 的在线 runtime flow。该流程用于生成消防应急辅助响应，不是现场指挥系统，也不授权真实世界执行。

## 总流程

```text
Scenario input
-> Structured incident
-> Rule matching
-> Evidence retrieval
-> Dynamic state query
-> Risk / Confidence Assessment
-> Agent Brain
-> Evidence Bundle / Citation Audit
-> Safety Checker
-> HITL
-> Deterministic Final Response
-> Optional Constrained LLM Briefing
-> Output Safety Checker
-> Final Display / Fallback
```

## 1. Scenario input

用户输入自然语言场景，例如建筑、楼层、起火区域、烟雾、通道、人员和请求动作。

输入只作为 demo 场景，不代表真实火场状态已被系统确认。

## 2. Structured incident

Scenario Parser 将场景整理为 structured incident，提取：

- location / floor / zone
- fire type
- smoke level
- trapped people signal
- blocked route signal
- requested action
- uncertainty indicators

## 3. Rule matching

系统匹配 4A stable rules、safety constraints 和 SOP templates。Rule matching 提供必须遵守的规则、禁止动作和人工确认条件。

## 4. Evidence retrieval

系统检索 4B GraphRAG-ready evidence，包括 evidence chunks、entities、relations、triples 和 graph traces。

Evidence retrieval 只返回本地证据资产中的可追溯结果；缺失证据不等于现实中不存在相关法规或 SOP。

## 5. Dynamic state query

Dynamic State DB / Dynamic Tools 查询 route、sensor、equipment、resource、occupancy 等动态状态，并保留：

- status
- confidence
- observed_at
- freshness / stale flag
- hazard flags
- uncertainty flags
- threshold-triggered events

动态状态是 demo / simulated state，不是实时火场系统。

## 6. Risk / Confidence Assessment

risk / confidence assessment 将规则严重性、动态风险、证据支持、数据 freshness、动态状态 confidence 和 human confirmation readiness 合并，生成：

- `risk_score`
- `risk_level`
- `confidence_score`
- `confidence_level`
- `decision_gate`
- `hazard_flags`
- `uncertainty_flags`

其中 `confidence_score` 表示 decision-readiness confidence，不是单纯传感器置信度。

## 7. Agent Brain

Agent Brain 基于规则、证据、动态状态和 risk / confidence assessment 生成：

- `candidate_actions`
- `blocked_actions`
- `missing_confirmations`
- uncertainty notes
- safety rationale

Agent Brain 只生成辅助决策对象，不执行动作。

## 8. Evidence Bundle / Citation Audit

Evidence Bundle 将 action-level 输出绑定到：

- source chunks
- matched rules
- graph traces

Citation Audit 统计 evidence coverage、missing evidence rate 和潜在 conflicting evidence。缺失或冲突证据必须进入保守处理或人工复核，不应被 LLM 自动补齐。

## 9. Safety Checker

Safety Checker 检查候选行动是否越过安全边界，包括：

- 是否依赖 blocked route
- 是否忽略 trapped people
- 是否缺少 power isolation / PPE / route freshness 等确认
- 是否存在 unsupported action
- 是否缺少 required blocked actions
- 是否应触发 HITL

Safety Checker 只做安全检查和辅助决策门控，不授权真实执行。

## 10. HITL

Human-in-the-loop 处理高风险、低置信度、缺失证据、冲突证据、stale state 或关键确认缺失的场景。

常见状态：

```text
awaiting_human_confirmation
human_confirmed
rejected_or_needs_revision
```

HITL 不等于真实现场授权；它只是 demo pipeline 中最终辅助响应能否生成的门控。

## 11. Deterministic Final Response

Deterministic Final Response 是 Safety Checker / HITL 之后的确定性辅助响应。它是最终展示的基础结果，并不依赖 LLM。

即使不启用 LLM，系统仍可输出 deterministic final response；如果 LLM briefing 被 Output Safety Checker 阻断，也应回退到该确定性结果。

## 12. Optional Constrained LLM Briefing

Constrained LLM briefing 是可选解释层。它读取已经结构化、已经安全门控的结果，将其改写成更易读的 briefing。

LLM 必须遵守以下边界：

- LLM 不生成 evidence id。
- LLM 不生成 chunk id、rule id 或 graph trace。
- LLM 不新增 unsupported action。
- LLM 不覆盖 Safety Checker。
- LLM 不绕过 HITL。
- LLM 不授权真实执行。
- LLM 不把 missing evidence 解释成现实中不存在规则。
- LLM 不把 conflicting evidence 自动裁决为正确。

## 13. Output Safety Checker

Output Safety Checker 检查 LLM 文本是否暗示真实执行授权、绕过人工确认、编造证据、过度确定现场事实或新增不安全动作。

如果 LLM briefing 被阻断，系统应回退到 deterministic final response。

## 14. Final Display / Fallback

Final display 优先展示通过 Output Safety Checker 的 LLM briefing；如果 LLM 未启用、失败、超时或被阻断，则回退到 deterministic final response。

最终响应必须保持：

```text
real_world_execution_allowed=False
```

这表示系统只提供辅助说明、风险提示、证据摘要、缺失确认和安全边界，不授权真实世界执行。
