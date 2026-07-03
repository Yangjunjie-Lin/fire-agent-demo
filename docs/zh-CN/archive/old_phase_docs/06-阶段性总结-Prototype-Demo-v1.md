# 阶段性总结：Prototype Demo v1

## 阶段定位

当前阶段可以定义为：

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

它完成的是 safe-by-default 的系统集成闭环，而不是所有模块的真实完整启用。

这个阶段的目标不是构建生产级消防指挥系统，而是证明当前 research prototype 已经可以通过一个 admin-facing facade，把在线事件流、只读数据摘要、离线知识 dry-run、评估 preview、版本化评估摘要和安全边界统一到一个可演示、可测试、可审计的闭环里。

## 已完成阶段

- Phase 1: Capability Map + Result Envelope
- Phase 2: Read-only Data Browser Adapter
- Phase 3: Evaluation Preview Adapter
- Phase 4: Offline Knowledge Dry-run Adapter
- Phase 5.1: Online Incident Flow -> Data Browser Link
- Phase 5.2: Online Incident Flow -> Evaluation Preview Link
- Phase 5.3: Offline Knowledge Flow -> Data Browser Link
- Phase 5.4: Offline Knowledge Flow -> Evaluation Preview Link
- Phase 5.5: Versioned Evaluation Summary v1 as the `evaluation_ablation` reporting component
- Phase 6: Admin Full System Walkthrough v1

## 当前能力地图

| Capability | Current Status | Mode | Meaning |
| --- | --- | --- | --- |
| Admin Control Plane | connected | run | admin facade 已可用 |
| Online Incident Flow | connected | run | 集成事件流程可运行 |
| Runtime Store + Audit | connected_cross_cutting | run | runtime JSONL 审计可用 |
| Data Browser | connected | read_only | 只读资产摘要 |
| Offline Knowledge Flow | preview_only | dry_run | 只做 dry-run，不执行 ingestion |
| Evaluation + Ablation | preview_only | preview | 只做评估预览，不跑 benchmark / ablation；包含 versioned reporting component |
| Full System Walkthrough | connected | run | 一键安全集成总览 |
| LLM Briefing | optional_disabled_by_default | off | 默认关闭 |
| Real-world Execution | disabled_by_design | forbidden | 禁止真实应急执行 |

## Full System Walkthrough 的作用

Full System Walkthrough 是当前阶段的推荐展示入口。它复用 `PrototypeAdminApp` 已有方法，串联：

- new incident input
- integrated online incident flow
- admin HITL workflow review state
- connected/read-only Data Browser
- offline knowledge dry-run
- evaluation preview
- `evaluation_ablation` versioned reporting component
- bounded full-system summary

推荐命令：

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

## 为什么可以作为阶段性结束

当前阶段已经形成一个可演示的 safe-by-default integration loop：

- 主要 capability 都能通过 admin facade 被解释、调用或预览。
- 每个输出都有安全边界字段。
- Cross-module links 能说明 online / offline / evaluation 的连接关系。
- Full-system walkthrough 能给出 bounded system-level summary。
- 关键测试覆盖 no-dump、read-only、preview-only、dry-run、安全字段和 CLI 路径。

因此，当前阶段可以作为 Prototype Demo v1 的阶段性结束点，用于 retrospective、汇报和下一阶段规划。

## 为什么不能说生产完成

当前系统不是生产级消防指挥系统。它不连接真实传感器、真实调度、真实执行系统或生产数据库；不执行自动离线知识入库；不重建 processed assets；不跑完整 benchmark；不授权疏散、进入、灭火、断电或任何真实世界应急动作。

它是 research demo，不是 field operation system。

## 当前限制

- real offline refresh execution deferred
- source registry database deferred
- crawler or scheduler execution deferred
- full ingestion database deferred
- processed asset write pipeline deferred
- KG rebuild deferred
- GraphRAG-ready evidence rebuild deferred
- full benchmark execution deferred
- scenario matrix execution deferred
- ablation execution deferred
- experiment/report database deferred
- UI server deferred
- JWT/OAuth/RBAC deferred
- real sensor connection not implemented
- production dispatch forbidden
