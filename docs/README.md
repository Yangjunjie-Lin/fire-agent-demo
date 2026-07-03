# Documentation

This directory is the navigation hub for the **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype.

The current canonical research narrative is maintained in Chinese under [zh-CN/README.md](zh-CN/README.md).

## Current Milestone

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

This means the project has completed a safe-by-default integration loop. It does not mean all real-world capabilities are fully enabled.

## Chinese Mainline Docs

| Document | Role |
| --- | --- |
| [中文文档索引](zh-CN/README.md) | Main Chinese documentation landing page |
| [00 项目概览](zh-CN/00-项目概览.md) | Current status, project goal, implemented / preview / disabled scope |
| [01 系统架构](zh-CN/01-系统架构.md) | Admin facade, online flow, data browser, dry-run and preview layers |
| [02 方法论与创新点](zh-CN/02-方法论与创新点.md) | Rule-Evidence-State Fusion, Dynamic REG, evidence traceability, HITL |
| [03 运行测试与下一步计划](zh-CN/03-运行测试与下一步计划.md) | Capability status, module mapping, demo route, tests, safety boundary, Phase 7 |

Historical docs are preserved under [zh-CN/archive/old_phase_docs/](zh-CN/archive/old_phase_docs/).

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

## English Reference Docs

English docs are retained as lightweight references. For current review and planning, prefer the Chinese mainline docs above.

| Document | Role |
| --- | --- |
| [00 Overview](en/00-overview.md) | General project overview |
| [01 Architecture](en/01-architecture.md) | Architecture reference |
| [05 Demo Guide](en/05-demo-guide.md) | Demo reference |
| [06 Development Guide](en/06-development-guide.md) | Development reference |

