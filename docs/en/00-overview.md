# Overview

Fire Emergency Agent Demo is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

It is not a production command system and does not authorize real-world emergency execution.

## Current Milestone

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

This milestone means the project has completed a safe-by-default integration loop. It does not mean all real-world capabilities are fully enabled.

## Current Status

Enabled / connected:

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
- Evaluation + Ablation: preview only
- Versioned Evaluation Summary: preview-only reporting
- Data Browser: read-only metadata summary only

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

Older showcase routes remain available for module-level demonstration and regression checks:

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

## Safety Boundary

- Research prototype only.
- `real_world_execution_allowed=False` is intentional.
- Admin approval is demo workflow state only.
- No real dispatch, BIM, GIS, IoT, sensor, or execution connection.
- Offline knowledge flow is dry-run only.
- Evaluation is preview-only.
- The admin demo does not modify processed assets.
- LLM briefing is optional and disabled by default.

The Chinese documentation under [../zh-CN/README.md](../zh-CN/README.md) is the current canonical research narrative.

