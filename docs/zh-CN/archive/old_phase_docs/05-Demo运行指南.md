# Demo 运行指南

## 当前推荐入口：Admin Full System Walkthrough

当前里程碑是：

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

推荐用 Admin Full System Walkthrough 做阶段性汇报和 retrospective demo：

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --full-system-walkthrough `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending `
  --no-runtime-write
```

该入口会输出 bounded full-system summary，覆盖 online incident flow、HITL/admin workflow state、connected/read-only Data Browser、offline knowledge dry-run、evaluation preview、`evaluation_ablation` versioned reporting component 和 safety boundary。它不执行真实调度、不连接真实传感器、不执行 automatic ingestion、不修改 processed assets、不运行 full benchmark/ablation，LLM 也默认关闭。

## Prototype Showcase

当前 research prototype 的推荐顶层展示入口是：

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

历史版本中，`scripts/showcase_prototype.py` 曾作为 safe-by-default showcase 入口。它委托 `scripts/demo/39_demo_prototype_control_panel.py` 这个 control panel implementation 输出当时的展示路线。默认情况下，它不自动入库、不修改 processed assets、不自动调用 LLM，也不授权真实世界执行。

推荐展示路线：

```text
Static Knowledge Refresh dry-run
-> Dynamic State / Threshold Event
-> Risk / Confidence Assessment
-> Agent Brain / Evidence Bundle
-> Safety Checker / HITL
-> Optional LLM Briefing + Output Safety
-> Scenario Matrix / Ablation
```

常用模块级 demo：

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/34_demo_scenario_matrix.py
```

Static Refresh 展示优先使用 dry-run / no-persist 风格：

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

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
- 可选择 Dynamic State Backend：`mock` 或 `sqlite`
- 请求 / 响应加密认证状态
- 审计链验证状态
- 最终辅助响应预览
- 可选启用 LLM-assisted Briefing
- 单独的 LLM Briefing tab
- LLM Output Safety Checker 状态、passed、findings 和 fallback
- 通过 `.env` 配置 SiliconFlow / DeepSeek API
- LLM skipped / timeout / failed 时自动 fallback 到 deterministic final response

建议手动验收以下情况：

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

4. unsafe LLM briefing 文本进入 LLM Output Safety Checker
   预期 LLM briefing status = blocked_by_output_safety
   预期 output_safety.status = blocked
   预期 output_safety.passed = False
   预期 findings 解释文本越界原因

5. approve_all=False
   预期 hitl_status = awaiting_human_confirmation
   预期 final_response_allowed = False

6. 中文 + approve_all=True + use_demo_keys=True + agent_brain_mode=hybrid_llm
   预期 agent_brain.stage = agent_brain_v2
   预期 agent_brain.mode = hybrid_llm_analysis
   预期 Safety Checker 仍在 LLM Agent Brain 层之后运行
   预期 real_world_execution_allowed = False

7. approve_all=True + reject CONFIRM_POWER_ISOLATION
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
python scripts/demo/25_demo_llm_briefing.py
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

## LLM Output Safety Checker Demo

LLM Output Safety Checker 是一个文本输出安全门。它检查的是 LLM 已经生成的自然语言文本，并且发生在 deterministic pipeline 已经完成之后。

它不替代：

- Safety Checker
- Human-in-the-loop
- `final_response_allowed`
- `real_world_execution_allowed`
- deterministic final response text

它的作用是阻断越过 demo 安全边界的 LLM 文本，例如声称无需进一步确认、暗示真实现场事实均已确认、授权真实世界执行，或给出不安全的灭火表述。

运行 unsafe output demo：

```powershell
python scripts/demo/28_demo_llm_output_safety.py
```

期望关键输出：

```text
llm_briefing.status: blocked_by_output_safety
llm_briefing.content: None
llm_briefing.fallback: Use deterministic final_response_composer.display_text.
llm_briefing.output_safety.status: blocked
llm_briefing.output_safety.passed: False
```

UI 会在 LLM Briefing tab 和 Pipeline Details tab 展示 `llm_briefing.output_safety.status`、`passed`、`findings` 和 `missing_requirements`。如果 LLM briefing 被阻断，deterministic final response 仍然可用。

## LLM Agent Brain Secure Pipeline Demo

`26_demo_llm_agent_brain.py` 单独运行 hybrid Agent Brain v2。`27_demo_secure_pipeline_llm_agent_brain.py` 用于验证同一个 brain mode 已经接入完整 secure pipeline。

运行单独的 LLM Agent Brain demo：

```powershell
python scripts/demo/26_demo_llm_agent_brain.py
```

运行包含 hybrid LLM Agent Brain 和 LLM-assisted final briefing 的完整 secure pipeline demo：

```powershell
python scripts/demo/27_demo_secure_pipeline_llm_agent_brain.py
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

## Dynamic State DB Demo

Dynamic State DB 是一个 demo 级 SQLite 动态状态库，用来模拟火场状态更新。它不是实时系统，也不连接 IoT、MQTT、WebSocket、Redis、BIM、GIS、调度系统或真实应急基础设施。

运行：

```powershell
python scripts/demo/29_demo_dynamic_state_db.py
```

期望输出包含：

```text
=== Initial Dynamic State ===
=== Tool Query Before Update ===
=== Apply Simulated Updates ===
=== Tool Query After Update ===
=== Event Log ===
```

该 demo 会展示这些状态变化：

- `west_evacuation_route`: `available` / stale -> `blocked` / fresh
- `smoke_exhaust_system`: `unknown` / stale -> `operational` / fresh
- `sprinkler_system`: `unknown` / stale -> `failed` / fresh
- `occupant_zone_3F_east`: `possible` -> `confirmed`，并带有 `trapped_people_estimate = 2`
- `3F_electrical_room`: 烟雾和温度升高
- `medical_team`: `standby` -> `dispatched`
- `search_and_rescue_team`: `awaiting_scba_check` / stale -> `ready` / fresh
- `fire_response_team`: `notified` -> `on_scene`
- `evacuation_team`: `standby` -> `dispatched`

freshness 会在查询时根据 `observed_at` 动态计算。生成的 SQLite 文件位于 `data/processed/4C_dynamic_tools/dynamic_state_demo.sqlite`，属于运行时 demo artifact，不应提交到 Git。

## 基础行为 Demo

```powershell
python scripts/demo/10_demo_behavior.py "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。"
```

期望输出包含结构化 incident、路由决策、风险等级、命中规则、证据 chunks、工具结果、过期数据提醒和人工确认标记。

## Agent Brain Demo

```powershell
python scripts/demo/14_demo_agent_brain.py
```

期望输出包含候选行动、禁止行动、证据引用、动态状态和确认任务。

## Response Composer Demo

```powershell
python scripts/demo/15_demo_response_composer.py
```

期望输出包含最终安全门控前的结构化辅助 briefing。

## Safety Checker Demo

```powershell
python scripts/demo/16_demo_safety_checker.py
```

期望输出包含安全状态和必须人工确认的事项。

## Human-in-the-loop Demo

```powershell
python scripts/demo/17_demo_human_in_the_loop.py
```

期望输出包含 `awaiting_human_confirmation`、`human_confirmed` 或 `rejected_or_needs_revision` 等状态。

## Final Response Demo

```powershell
python scripts/demo/18_demo_final_response.py --approve-all
```

期望输出：

```text
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## Crypto Auth Demo

```powershell
python scripts/demo/20_demo_crypto_auth.py
python scripts/demo/21_demo_crypto_auth_v1_1.py
```

期望输出包含有效签名、成功解密验签路径和篡改检测示例。

## Audit Demo

```powershell
python scripts/demo/22_demo_audit_log.py
```

期望输出包含审计链验证结果和篡改可见性示例。

## Key Management Demo

```powershell
python scripts/demo/24_demo_key_manager.py
```

期望输出包含 demo identity key material 和 public key registry 信息。

## Secure Full Pipeline

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

期望关键输出：

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## 安全链路专项展示

```powershell
python scripts/showcase_secure_pipeline.py
```

这会使用持久化 demo keys，并模拟人工确认通过。它是 secure pipeline top-level showcase，用于展示 Crypto Auth / Audit / Key Management supporting infrastructure，不是完整 research prototype 的总入口。

## 人工确认拒绝模式

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --reject CONFIRM_POWER_ISOLATION
```

期望关键输出：

```text
hitl_status: rejected_or_needs_revision
final_status: blocked_by_human_review
final_response_allowed: False
```

## DB-backed Dynamic Tools Pipeline Demo

4C tool runner 现在可以通过 `dynamic_state_backend="sqlite"` 从 SQLite Dynamic State DB 读取状态，而不只是使用固定 JSON mock state。这条路径保留现有 tool result schema、Dynamic KG update、Safety Checker、Human-in-the-loop 和 Final Response Composer。

运行：

```powershell
python scripts/demo/30_demo_db_backed_dynamic_tools.py
```

期望关键输出：

```text
tool_results.stage: tool_runner_v3
tool_results.tool_mode: sqlite_dynamic_tools_with_state_store_and_dynamic_kg
tool_results.dynamic_state_backend: sqlite
west_evacuation_route.status: blocked
smoke_exhaust_system.status: operational
sprinkler_system.status: failed
occupant_zone_3F_east.status: confirmed
occupant_zone_3F_east.trapped_people_estimate: 2
medical_team.status: dispatched
search_and_rescue_team.status: ready
evacuation_team.status: dispatched
fire_response_team.status: on_scene
safety_checker.status: pass_with_human_confirmation
final_response_composer.final_status: final_assistive_response_ready
final_response_composer.real_world_execution_allowed: False
```

在已经通过 `29_demo_dynamic_state_db.py` 或 `30_demo_db_backed_dynamic_tools.py` seed demo DB 之后，secure pipeline 也可以直接通过 CLI 指定 DB 后端：

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --dynamic-state-backend sqlite --dynamic-state-db-path data/processed/4C_dynamic_tools/dynamic_state_demo.sqlite
```

如果不指定 backend，pipeline 会继续使用现有 mock dynamic state 行为。

## Occupancy Dynamic Tool Demo

`31_demo_occupancy_dynamic_tool.py` 专门展示 pipeline-level occupancy tool。它会展示 DB 中 `occupant_zone_3F_east` 从 `possible` 更新为 `confirmed`，验证 `get_occupancy_status` 已经进入 secure pipeline，并确认 Agent Brain 会把 possible rescue context 升级为 confirmed rescue context。

运行：

```powershell
python scripts/demo/31_demo_occupancy_dynamic_tool.py
```

期望关键输出：

```text
db.before.occupant_zone_3F_east.status: possible
db.after.occupant_zone_3F_east.status: confirmed
tool_results.executed_tools: [..., 'get_occupancy_status', ...]
tool_results.dynamic_risk_signals: [..., 'trapped_people_confirmed', 'trapped_people_count_confirmed']
occupant_zone_3F_east.status: confirmed
occupant_zone_3F_east.trapped_people_estimate: 2
agent_brain.dynamic_state_used.occupancy.status: confirmed
ACT_RESCUE_PREPARE.title: Prepare confirmed rescue and medical response
final_response_composer.real_world_execution_allowed: False
```
