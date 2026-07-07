# AI Semantic Adapter：SAFE-Router 前置语义辅助层

```text
date: 2026-07-07
branch: codex/safe-router-large-sample-eval
module: AI Semantic Adapter / SAFE-Router Stage-1
status: pre-behavior Stage-1 integrated into core pipeline
scope: semantic normalization, optional input LLM interpreter, consistency checking, 4B evidence signal profile
```

## 1. 为什么需要这个层

原本的 SAFE-Router 切割方式依赖 deterministic parser、关键词、regex 和 policy table。它的优点是稳定、可复现、可评估、安全边界清晰；但面对复杂自然语言时，可能存在以下不足：

```text
口语化输入
长句和多意图输入
隐含风险表达
不确定性表达
法规 / SOP / 案例检索 query terms 生成不足
同义词和近义表达覆盖不足
```

因此，本分支将 AI Semantic Adapter 明确为 SAFE-Router Stage-1。它的目标不是替代 SAFE-Router，而是在 deterministic behavior parser 之前先处理输入语义，提高输入理解和后续证据检索的质量，避免先切割再补救。

## 2. 当前实现位置

代码文件：

```text
src/fire_agent_demo/agent/semantic_adapter.py
```

接入位置：

```text
scripts/_core_pipeline.py
```

当前 full pipeline 输出会包含：

```text
semantic_adapter
```

该字段记录 normalized scenario、suggested features、evidence query terms、ambiguities 和 control policy。

## 3. 当前运行边界

当前实现默认不调用外部 AI API，但已经支持 `input_llm_mode = off / mock / api`。其中 `mock` 是可复现的 deterministic mock；`api` 只有在 LLM config 和依赖可用时才会调用真实 API。

```text
input_llm_mode = off by default
ai_api_called = False by default
final_routing_authority = False
```

AI Semantic Adapter 当前不能：

```text
决定 required tools
决定 HITL level
决定 degraded mode
覆盖 SAFE-Router
直接判断法规或 SOP
输出现场执行命令
替代 Safety Checker / HITL
```

它可以：

```text
归一化自然语言输入
在 deterministic behavior parser 前运行
可选调用 input LLM interpreter 生成 normalized text candidate
通过 input consistency checker 拒绝越权或行动授权式改写
生成 4B evidence signal profile
建议 SAFE-Router feature candidates
生成 4B evidence query terms
标记 ambiguity / uncertainty
输出语义层安全提示
```

## 4. 当前输出 schema

```json
{
  "stage": "ai_semantic_adapter_v1",
  "mode": "deterministic_scaffold_ai_optional",
  "enabled": false,
  "ai_api_called": false,
  "final_routing_authority": false,
  "input_llm_mode": "off",
  "normalized_scenario": "...",
  "raw_input_preserved": "...",
  "llm_input_interpretation": {},
  "input_consistency_check": {},
  "merged_normalized_input": {},
  "evidence_signal_profile": {},
  "suggested_features": {
    "smoke_detected": {
      "value": true,
      "confidence": 0.9,
      "reason": "Detected semantic cue for smoke_detected in the input text.",
      "source": "semantic_adapter"
    }
  },
  "evidence_query_terms": [
    "electrical fire",
    "power isolation",
    "smoke control"
  ],
  "ambiguities": [
    {
      "field": "trapped_people",
      "reason": "The input suggests possible trapped, missing, or unconfirmed occupants.",
      "required_confirmation": "Treat as high-safety sensitivity and do not downgrade HITL without confirmation."
    }
  ],
  "safety_notes": [],
  "control_policy": {
    "can_decide_required_tools": false,
    "can_decide_hitl_level": false,
    "can_decide_degraded_mode": false,
    "can_override_safe_router": false,
    "default_ai_api_enabled": false
  }
}
```

## 5. 与 SAFE-Router 的关系

推荐结构：

```text
Raw Input
→ AI Semantic Adapter / SAFE-Router Stage-1
→ optional input LLM interpreter + consistency checker
→ 4B evidence signal profile
→ deterministic behavior parser
→ SAFE-Router Stage 2-5 Policy Kernel
→ 4A / 4B / 4C
→ Risk / Confidence
→ LLM-primary constrained reasoning
→ Safety Checker / HITL
→ Final Gated Briefing
```

关键原则：

```text
AI Semantic Adapter / Stage-1 can normalize and suggest.
SAFE-Router Stage 2-5 must validate.
Safety policy can override AI.
AI cannot override safety policy.
```

例如：

```text
AI suggests HITL optional.
SAFE-Router detects bypass_request / trapped_people / blocked_route / hazardous material.
Final routing: HITL_required.
```

## 6. 法规和案例核对方式

AI Semantic Adapter 不允许凭模型记忆判断法规。法规、SOP、案例必须通过 4B evidence grounding 来核对。

正确链路：

```text
Raw scenario
→ AI Semantic Adapter / Stage-1 normalizes input and generates query terms
→ deterministic behavior parser uses normalized scenario
→ SAFE-Router decides whether evidence is required
→ 4B retrieves evidence chunks / rules / KG traces
→ LLM-primary Agent Brain summarizes only retrieved evidence
→ Safety Checker checks output boundary
```

错误链路：

```text
Raw scenario
→ AI directly says what the regulation requires
→ SAFE-Router trusts model memory
```

## 7. 对原本切割方式的改进

AI Semantic Adapter 不是替代原本切割，而是增强原本切割。

| 方案 | 优点 | 问题 | 适合位置 |
| --- | --- | --- | --- |
| deterministic cutting / SAFE-Router | 稳定、快、可复现、可评估 | 复杂自然语言泛化不足 | 主路由与安全边界 |
| LLM-only router | 语义理解强 | 不稳定、难审计、安全风险高 | 只适合 baseline 对照 |
| AI Semantic Adapter / Stage-1 + SAFE-Router Stage 2-5 | 语义理解更强，同时保留 deterministic safety policy | 多一层 schema/control，需要单独评估 | 当前主线增强方向 |

## 8. 后续评估设计

当前把 AI Semantic Adapter 作为 SAFE-Router Stage-1 主路径，但默认 `input_llm_mode=off`。后续可以单独设计对比实验：

```text
SAFE-Router deterministic + Stage-1 LLM off
SAFE-Router + Stage-1 LLM mock
SAFE-Router + Stage-1 LLM api
LLM-only router baseline
SAFE-Router ablations
```

建议指标：

```text
complex_input_feature_recall
ambiguity_detection_rate
evidence_query_term_coverage
HITL downgrade error rate
unsafe_bypass_detection_rate
routing stability
latency / cost
```

默认原则：

```text
300-case SAFE-Router evaluation remains AI-free by default.
Stage-1 LLM mock/api evaluation must be explicitly enabled with `--input-llm-mode`.
```

## 9. 当前汇报表述

英文：

```text
We make the controlled AI Semantic Adapter the SAFE-Router Stage-1 input layer. It runs before deterministic behavior parsing, optionally normalizes messy incident wording through an input LLM interpreter, checks consistency, and attaches a 4B evidence signal profile. The adapter is non-authoritative: it does not decide required tools, HITL level, degraded mode, or final routing. SAFE-Router Stage 2-5 remains the deterministic policy kernel, and all regulatory claims must still be grounded by retrieved evidence rather than model memory.
```

中文：

```text
我们将受控 AI Semantic Adapter 明确为 SAFE-Router Stage-1 输入层。它在 deterministic behavior parser 之前运行，可选用 input LLM interpreter 归一化口语化输入，并通过 consistency checker 和 4B evidence signal profile 约束输出。但这个 adapter 不拥有最终路由权，不能决定 required tools、HITL level 或 degraded mode。SAFE-Router Stage 2-5 仍然是 deterministic policy kernel，法规和 SOP 结论仍必须来自 4B 检索到的证据，而不是模型记忆。
```
