# 消防应急智能体 Demo

[English](README.md) | 中文说明

本项目是一个面向消防应急辅助决策的 **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype。

> 本项目仅用于研究演示，不授权任何真实世界应急执行。

## Current Milestone / 当前里程碑

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

当前阶段完成的是 safe-by-default 的系统集成闭环，不是所有模块的真实完整启用。

已连接 / 可运行：

- Admin Control Plane
- Online Incident Flow
- Runtime Store + Audit
- Read-only Data Browser
- Safety + HITL Boundary
- Full System Walkthrough
- Capability Map
- Result Envelope

preview-only / dry-run / safe-mode only：

- Offline Knowledge Flow: dry-run only
- Evaluation + Ablation: preview only, including the `evaluation_ablation` versioned reporting component

禁用或默认关闭：

- LLM Briefing: optional and disabled by default
- Real-world Emergency Execution: disabled by design / forbidden
- Production dispatch: forbidden
- Real sensor connection: not implemented

## Recommended Demo Route / 推荐 Demo 路线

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

`--full-system-walkthrough` 是当前推荐的 integrated demo route。它输出 bounded full-system summary，覆盖 online incident flow、HITL/admin workflow state、connected/read-only Data Browser、offline knowledge dry-run、evaluation preview 和 `evaluation_ablation` 下的 versioned reporting component。

旧 showcase route 仍可用于 module-level demonstration 或 regression checks：

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

较小粒度的回归检查使用新的三层脚本结构：

```powershell
python scripts/smoke/01_smoke_capability_map.py
python scripts/smoke/03_smoke_data_browser_readonly.py
python scripts/smoke/04_smoke_offline_knowledge_dryrun.py
python scripts/smoke/05_smoke_evaluation_preview.py
python scripts/full_system/01_full_system_walkthrough.py --no-runtime-write
```

## Documentation Index / 文档索引

当前中文 canonical docs 从这里开始：

- [中文文档索引](docs/zh-CN/README.md)
- [项目概览](docs/zh-CN/00-项目概览.md)
- [系统架构](docs/zh-CN/01-系统架构.md)
- [方法论与创新点](docs/zh-CN/02-方法论与创新点.md)
- [模块映射与能力地图](docs/zh-CN/03-模块映射与能力地图.md)
- [Demo 运行与测试指南](docs/zh-CN/04-Demo运行与测试指南.md)
- [安全边界与 HITL](docs/zh-CN/05-安全边界与HITL.md)
- [Prototype Demo v1 阶段性总结](docs/zh-CN/06-阶段性总结-Prototype-Demo-v1.md)
- [下一阶段计划：Full Capability Invocation](docs/zh-CN/07-下一阶段计划-Full-Capability-Invocation.md)

历史阶段稿和旧专题说明保存在 [docs/zh-CN/archive/](docs/zh-CN/archive/)。

## Safety Boundary / 安全边界

本项目是 research prototype，不是生产级消防指挥系统。

- `real_world_execution_allowed=False` 是有意设计。
- Admin approval 只代表 demo workflow state，不确认真实现场事实，也不授权真实应急执行。
- 系统不连接真实调度、BIM、GIS、IoT、传感器或现场执行系统。
- Admin demo 不修改 `data/processed/`。
- Offline Knowledge Flow 只是 dry-run，不执行 automatic ingestion。
- Evaluation 只是 preview，不运行 full benchmark、scenario matrix 或 ablation。
- LLM briefing 是可选层，默认关闭。
- Full System Walkthrough 是 bounded research-demo summary，不是 production orchestration。

## Testing Commands / 测试命令

```powershell
python -m compileall src scripts tests
python -m unittest tests/test_admin_control_panel_v2.py -v
python -m unittest tests/test_script_consolidation.py -v
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

推荐 smoke test：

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

## Next Stage / 下一阶段

推荐下一阶段分支：

```text
feature/capability-invocation-matrix-v1
```

下一阶段任务：

```text
Phase 7: Capability Invocation Matrix v1
```

目标是系统性调用每一个 safe 或 previewable capability，验证 forbidden capability 仍保持 non-executable，并记录 invocation status、mode、result envelope、安全字段、读写行为、deferred reason，以及是否适合进一步模块升级。
