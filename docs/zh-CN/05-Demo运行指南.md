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
- 请求 / 响应加密认证状态
- 审计链验证状态
- 最终辅助响应预览

建议手动验收 4 种情况：

```text
1. 中文 + approve_all=True + use_demo_keys=True
   预期 final_status = final_assistive_response_ready

2. English + approve_all=True + use_demo_keys=True
   预期 UI 外壳变英文，pipeline 结果不变

3. approve_all=False
   预期 hitl_status = awaiting_human_confirmation

4. approve_all=True + reject CONFIRM_POWER_ISOLATION
   预期 final_status = blocked_by_human_review
```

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
