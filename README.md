# Fire Emergency Agent Demo

[中文说明](README.zh-CN.md) | English

Fire Emergency Agent Demo is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research demo only. This repository does not authorize real-world emergency execution.

## Current Milestone

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

The project has completed a safe-by-default integration loop. It has not completed full real-world capability execution.

Currently enabled / connected:

- Admin Control Plane
- Online Incident Flow
- Runtime Store + Audit
- Read-only Data Browser
- Safety + HITL Boundary
- Full System Walkthrough
- Capability Map
- Result Envelope

Preview-only / dry-run / safe-mode only:

- Offline Knowledge Flow: dry-run only
- Evaluation + Ablation: preview only, including the `evaluation_ablation` versioned reporting component

Disabled by design or optional off:

- LLM Briefing: optional and disabled by default
- Real-world Emergency Execution: disabled by design / forbidden
- Production dispatch: forbidden
- Real sensor connection: not implemented

## Recommended Demo Route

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

`--full-system-walkthrough` is the recommended current demo route. It produces a bounded full-system summary across online incident flow, HITL/admin workflow state, connected/read-only Data Browser, offline knowledge dry-run, evaluation preview, and the `evaluation_ablation` versioned reporting component.

Older showcase routes are still available for module-level demonstration or regression checks:

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

For smaller regression checks, use the consolidated script layers:

```powershell
python scripts/smoke/01_smoke_capability_map.py
python scripts/smoke/03_smoke_data_browser_readonly.py
python scripts/smoke/04_smoke_offline_knowledge_dryrun.py
python scripts/smoke/05_smoke_evaluation_preview.py
python scripts/full_system/01_full_system_walkthrough.py --no-runtime-write
```

## Documentation Index

Start from the Chinese documentation index:

- [docs/zh-CN/README.md](docs/zh-CN/README.md)
- [Project overview](docs/zh-CN/00-项目概览.md)
- [Architecture](docs/zh-CN/01-系统架构.md)
- [Methodology and innovation points](docs/zh-CN/02-方法论与创新点.md)
- [Module mapping and capability map](docs/zh-CN/03-模块映射与能力地图.md)
- [Demo and testing guide](docs/zh-CN/04-Demo运行与测试指南.md)
- [Safety boundary and HITL](docs/zh-CN/05-安全边界与HITL.md)
- [Prototype Demo v1 retrospective](docs/zh-CN/06-阶段性总结-Prototype-Demo-v1.md)
- [Next-stage plan: Full Capability Invocation](docs/zh-CN/07-下一阶段计划-Full-Capability-Invocation.md)

Archived historical docs are preserved under [docs/zh-CN/archive/](docs/zh-CN/archive/).

## Safety Boundary

This is a research prototype, not a production command system.

- `real_world_execution_allowed=False` is intentional.
- Admin approval is demo workflow state only; it does not confirm real-world field facts or authorize emergency execution.
- The system does not connect to real dispatch, BIM, GIS, IoT, sensor, or execution systems.
- The admin demo does not modify `data/processed/`.
- Offline Knowledge Flow is dry-run only and does not perform automatic ingestion.
- Evaluation is preview-only and does not execute full benchmark, scenario matrix, or ablation runs.
- LLM briefing is optional and disabled by default.
- Full System Walkthrough is a bounded research-demo summary, not production orchestration.

## Testing Commands

```powershell
python -m compileall src scripts tests
python -m unittest tests/test_admin_control_panel_v2.py -v
python -m unittest tests/test_script_consolidation.py -v
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

Recommended smoke test:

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

## Next Stage

Recommended next branch:

```text
feature/capability-invocation-matrix-v1
```

Next task:

```text
Phase 7: Capability Invocation Matrix v1
```

Goal: systematically invoke every safe or previewable capability, verify forbidden capabilities remain non-executable, and record invocation status, mode, result envelope, safety flags, read/write behavior, deferred reason, and readiness for deeper module upgrade.
