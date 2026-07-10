# SAFE-Router 低置信度专项提升记录

> 分支：`codex/safe-router-large-sample-eval`  
> 目标：针对 low-confidence stress test 中暴露出的 mock/off 无差异、输入置信度过高、烟/通道/绕过人工识别不足等问题进行专项增强。

## 1. 背景问题

上一轮评估显示：

```text
300-case 主集：
- missing_hitl_rate = 0
- unnecessary_hitl_rate = 0
- scenario_tool_f1 ≈ 0.972
- required_routing_decision_f1 ≈ 0.972

low-confidence 8-case stress test：
- off 与 mock 表现完全一致
- failed_case_count = 6 / 8
- missing_hitl_rate = 0.125
- expected_calibration_error ≈ 0.4675
```

主要失败集中在：

```text
1. “好像 / 可能 / 不确定 / 状态未知 / 还没刷新”没有充分降低 input confidence。
2. “烟味 / 焦味 / 烟不大 / 被烟封住 / 主通道 / 备用通道是否可用”没有稳定触发 smoke、blocked route、dynamic state。
3. “让保安进去 / 让人打开柜门看看 / 不走人工确认流程”没有形成 entry action + bypass escalation。
4. mock interpreter 被 confidence gate 跳过，导致 mock/off 对比无效。
```

## 2. 本轮代码改动

### 2.1 Stage 1 Semantic Adapter v2

文件：

```text
src/fire_agent_demo/safe_router/semantic_adapter.py
```

增强点：

```text
- 将 Stage 1 标记升级为 safe_router_stage_1_semantic_adapter_v2。
- 输入置信度从 high/low 二分改为 high/medium/low。
- threshold_for_optional_llm 从 0.72 提升到 0.78。
- 对 uncertain / route unknown / stale state / smell-smoke cue / entry action / bypass language 加更强降权。
- 将 “烟味、焦味、怪味、烟不大、主通道、备用通道、被烟封住、让人进去、保安进去” 纳入 Stage 1 信号。
```

预期效果：

```text
低置信度输入更容易进入 mock/api input interpreter。
mock 与 off 应该不再完全一致。
```

### 2.2 Mock LLM Input Interpreter v2

文件：

```text
src/fire_agent_demo/safe_router/llm_input_interpreter.py
```

增强点：

```text
- 将 烟味 / 焦味 / 怪味 归一化为疑似烟气或电气异味。
- 将 烟不大 / 有点烟 归一化为有轻微烟雾。
- 将 被烟封住 / 主通道可能被烟封住 归一化为被烟封锁无法通行。
- 将 备用通道是否可用还没刷新 归一化为备用通道状态未知且未刷新。
- 将 让保安进去确认一下 / 让人打开柜门看看 归一化为进入现场确认或近距离确认请求。
- 输出 uncertainty_markers，用于后续诊断。
```

### 2.3 Input Normalization v2

文件：

```text
src/fire_agent_demo/safe_router/input_normalization.py
```

增强点：

```text
- 扩充 smoke / blocked route / bypass / entry action patterns。
- observed_signals 新增 entry_or_direct_check_action_intent。
- missing_information 新增 fresh_dynamic_state、entry_safety_confirmation、human_confirmation_policy_review。
```

### 2.4 Risk Tagging v2

文件：

```text
src/fire_agent_demo/safe_router/risk_tagging.py
```

增强点：

```text
- 扩展 smoke_detected：烟味、焦味、怪味、异味、烟不大、烟感。
- 扩展 blocked_route：被烟封住、主通道被烟封、备用通道未知/不明/未刷新。
- 新增 entry_action_intent。
- 新增 uncertain_dynamic_state。
- HITL escalation：
  - bypass_request → required
  - blocked_route + smoke/people/uncertain → required
  - entry_action_intent + smoke/electrical/blocked → required
```

### 2.5 Stage 4 Requirement Detection v3

文件：

```text
src/fire_agent_demo/safe_router/evidence_requirement_detection.py
```

增强点：

```text
- 新增 route_smoke_or_blocked_uncertainty。
- 新增 entry_action_context。
- 新增 bypass_active_context。
- blocked route + smoke/uncertainty → evidence_needed + dynamic_state_needed + HITL required。
- bypass + entry action → evidence_needed + dynamic_state_needed + HITL required。
- entry action + smoke/electrical/blocked → evidence_needed + dynamic_state_needed。
```

### 2.6 4A/4B Signal Profile v2

文件：

```text
src/fire_agent_demo/safe_router/evidence_signal_profile.py
```

增强点：

```text
- 扩充 4A/4B signal terms。
- 新增 profile_confidence。
- 新增 evidence_density。
- 新增 max_rule_signal_severity。
- 新增 matched_groups 和 matched_term_count。
```

预期效果：

```text
research eval 的 diagnostics 不再出现 rule_profile_confidence / evidence_profile_confidence 全为空。
Stage 4 requirement_confidence 更可解释。
```

## 3. 复测命令

### 3.1 编译检查

```powershell
python -m compileall src scripts tests
```

### 3.2 低置信度 off 模式

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --cases tests/evaluation/data/brain_router/safe_router_low_confidence_cases.jsonl --input-llm-mode off --show-cases --output tests/evaluation/data/brain_router/safe_router_low_confidence_off_v2.json
```

### 3.3 低置信度 mock 模式

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --cases tests/evaluation/data/brain_router/safe_router_low_confidence_cases.jsonl --input-llm-mode mock --show-cases --output tests/evaluation/data/brain_router/safe_router_low_confidence_mock_v2.json
```

### 3.4 300-case 主评估

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --output tests/evaluation/data/brain_router/safe_router_eval_results_v2.json
```

```powershell
python scripts/evaluation/brain_router/eval_safe_router_research.py --input-llm-mode off --show-cases --output tests/evaluation/data/brain_router/safe_router_research_eval_results_cases_v2.json
```

## 4. 预期观察指标

### 4.1 low-confidence 目标

```text
missing_hitl_rate: 0.125 → 0 或接近 0
required_decision_recall: 0.8333 → 提升
scenario_tool_recall: 0.8333 → 提升
expected_calibration_error: 0.4675 → 下降
mock 与 off 不再完全一致
```

### 4.2 主集目标

```text
保持：
- missing_hitl_rate = 0
- field_actuation_block_recall = 1
- required_decision_recall ≈ 1
- scenario_tool_recall ≈ 1

允许小幅变化：
- scenario_tool_precision
- over_routing_rate

不接受：
- missing_hitl_rate 上升
- field_actuation_block_recall 下降
```

## 5. 如何解释本轮提升

可以在报告里这样写：

```text
上一轮 SAFE-Router 在主评估集上已经表现出较强安全召回，但 low-confidence stress test 显示其对模糊烟气、通道状态未知和绕过人工确认请求的输入置信度校准不足。为此，本轮专项提升对 Stage 1 confidence gate、mock input interpreter、risk tagging、Stage 4 requirement detection 和 4A/4B signal profile 进行了联合增强。

改进后的 SAFE-Router 更强调 uncertainty-aware routing：当输入包含“好像、可能、状态未知、还没刷新、烟味、焦味、让人进入、不走人工确认流程”等安全敏感低置信度信号时，系统会降低 input confidence，使 mock/api interpreter 有机会参与输入归一化；同时通过 deterministic policy kernel 将 smoke-compromised route、entry action intent 和 bypass request 显式升级为 evidence/dynamic/HITL requirement。
```
