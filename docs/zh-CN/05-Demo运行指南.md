# Demo 运行指南

## Streamlit UI Demo

运行双语 Web UI：

```powershell
streamlit run app.py
```

UI 支持：

- 中文 / English 切换
- 现场场景输入
- 持久化 demo keys
- 模拟人工确认通过
- 选择拒绝的人工确认项
- 可选择 Agent Brain mode：`rule_based` 或 `hybrid_llm`
- 请求 / 响应加密认证状态
- 审计链验证状态
- 最终辅助响应预览
- 可选启用 LLM-assisted Briefing
- 单独的 LLM Briefing tab
- 通过 `.env` 配置 SiliconFlow / DeepSeek API
- LLM skipped / timeout / failed 时自动 fallback 到 deterministic final response

建议手动验收 5 种情况：

```text
1. 中文 + approve_all=True + use_demo_keys=True + enable_llm_briefing=False
   预期 final_status = final_assistive_response_ready
   预期 real_world_execution_allowed = False
   预期 deterministic final response 正常显示

2. 中文 + approve_all=True + use_demo_keys=True + enable_llm_briefing=True + 有效 .env
   预期 LLM status = ok
   预期 LLM Briefing tab 显示生成的 briefing 文本
   预期 deterministic final response 仍然可用

3. enable_llm_briefing=True + 缺少 SILICONFLOW_API_KEY
   预期 LLM status = skipped
   预期 reason = Missing SILICONFLOW_API_KEY or LLM_API_KEY.
   预期 deterministic final response 仍然可用

4. approve_all=False
   预期 hitl_status = awaiting_human_confirmation
   预期 final_response_allowed = False

5. 中文 + approve_all=True + use_demo_keys=True + agent_brain_mode=hybrid_llm
   预期 agent_brain.stage = agent_brain_v2
   预期 agent_brain.mode = hybrid_llm_analysis
   预期 Safety Checker 仍在 LLM Agent Brain 层之后运行
   预期 real_world_execution_allowed = False

6. approve_all=True + reject CONFIRM_POWER_ISOLATION
   预期 final_status = blocked_by_human_review
   预期 final_response_allowed = False
   预期 LLM 不得覆盖 blocked final status
```

## LLM-assisted Briefing CLI Demo

运行 LLM demo 前，先从 `.env.example` 复制本地配置文件，并设置 `SILICONFLOW_API_KEY`：

```powershell
copy .env.example .env
```

运行：

```powershell
python scripts/25_demo_llm_briefing.py
```

期望输出包含两个部分：

```text
=== Deterministic Final Response ===
=== LLM-assisted Briefing ===
```

当 LLM 调用成功时：

```text
LLM status: ok
```

当缺少 API key 时：

```text
LLM status: skipped
reason: Missing SILICONFLOW_API_KEY or LLM_API_KEY.
```

当 LLM 调用超时或失败时，deterministic final response 仍应正常输出。

LLM-assisted Briefing 只是辅助解释层，不授权真实世界执行，也不会覆盖 Safety Checker、Human-in-the-loop 或 deterministic final response。

## LLM Agent Brain Secure Pipeline Demo

`26_demo_llm_agent_brain.py` 单独运行 hybrid Agent Brain v2。`27_demo_secure_pipeline_llm_agent_brain.py` 用于验证同一个 brain mode 已经接入完整 secure pipeline。

运行单独的 LLM Agent Brain demo：

```powershell
python scripts/26_demo_llm_agent_brain.py
```

运行包含 hybrid LLM Agent Brain 和 LLM-assisted final briefing 的完整 secure pipeline demo：

```powershell
python scripts/27_demo_secure_pipeline_llm_agent_brain.py
```

当 LLM 调用成功时，期望关键输出包括：

```text
agent_pipeline.agent_brain.stage: agent_brain_v2
agent_pipeline.agent_brain.mode: hybrid_llm_analysis
agent_pipeline.agent_brain.llm_status: ok
agent_pipeline.agent_brain.fallback_used: False
agent_pipeline.safety_checker.status: pass_with_human_confirmation
agent_pipeline.final_response_composer.final_status: final_assistive_response_ready
agent_pipeline.llm_briefing.status: ok
agent_pipeline.final_response_composer.real_world_execution_allowed: False
```

如果 LLM Agent Brain 被跳过、不可用或超时，secure pipeline 仍应保留 deterministic Agent Brain schema，并继续经过 Safety Checker、Human-in-the-loop 和 Final Response Composer。LLM Agent Brain 不得改写 `candidate_actions`、`blocked_actions` 或 `missing_confirmations`。

## 基础行为 Demo

```powershell
python scripts/10_demo_behavior.py "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。"
```

期望输出包含结构化 incident、路由决策、风险等级、命中规则、证据 chunks、工具结果、过期数据提醒和人工确认标记。

## Agent Brain Demo

```powershell
python scripts/14_demo_agent_brain.py
```

期望输出包含候选行动、禁止行动、证据引用、动态状态和确认任务。

## Response Composer Demo

```powershell
python scripts/15_demo_response_composer.py
```

期望输出包含最终安全门控前的结构化辅助 briefing。

## Safety Checker Demo

```powershell
python scripts/16_demo_safety_checker.py
```

期望输出包含安全状态和必须人工确认的事项。

## Human-in-the-loop Demo

```powershell
python scripts/17_demo_human_in_the_loop.py
```

期望输出包含 `awaiting_human_confirmation`、`human_confirmed` 或 `rejected_or_needs_revision` 等状态。

## Final Response Demo

```powershell
python scripts/18_demo_final_response.py --approve-all
```

期望输出：

```text
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## Crypto Auth Demo

```powershell
python scripts/20_demo_crypto_auth.py
python scripts/21_demo_crypto_auth_v1_1.py
```

期望输出包含有效签名、成功解密验签路径和篡改检测示例。

## Audit Demo

```powershell
python scripts/22_demo_audit_log.py
```

期望输出包含审计链验证结果和篡改可见性示例。

## Key Management Demo

```powershell
python scripts/24_demo_key_manager.py
```

期望输出包含 demo identity key material 和 public key registry 信息。

## Secure Full Pipeline

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

期望关键输出：

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## 一键展示

```powershell
python scripts/showcase_secure_pipeline.py
```

这会使用持久化 demo keys，并模拟人工确认通过。

## 人工确认拒绝模式

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --reject CONFIRM_POWER_ISOLATION
```

期望关键输出：

```text
hitl_status: rejected_or_needs_revision
final_status: blocked_by_human_review
final_response_allowed: False
```
