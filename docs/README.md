# Documentation

This directory is the navigation hub for the **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype.

The current canonical research narrative is maintained in Chinese under [zh-CN/README.md](zh-CN/README.md). English documents remain useful overview references, but the Chinese docs are the source of truth for the current Prototype Demo v1 retrospective and Phase 7 planning.

## Current Milestone

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

This means the project has completed a safe-by-default integration loop. It does not mean all real-world capabilities are fully enabled.

## Chinese Canonical Docs

| Document | Role |
| --- | --- |
| [中文文档索引](zh-CN/README.md) | Main Chinese documentation landing page |
| [00 项目概览](zh-CN/00-项目概览.md) | Current status, project goal, demo route, limitations |
| [01 系统架构](zh-CN/01-系统架构.md) | Admin facade, online flow, data layer, evaluation preview, deferred capabilities |
| [02 方法论与创新点](zh-CN/02-方法论与创新点.md) | Rule-Evidence-State Fusion, Dynamic REG, GraphRAG-ready evidence, HITL |
| [03 模块映射与能力地图](zh-CN/03-模块映射与能力地图.md) | Research concept to module / capability status mapping |
| [04 Demo 运行与测试指南](zh-CN/04-Demo运行与测试指南.md) | Recommended route, CLI usage, verification commands |
| [05 安全边界与 HITL](zh-CN/05-安全边界与HITL.md) | Admin approval, HITL, LLM, offline, evaluation, forbidden capabilities |
| [06 Prototype Demo v1 阶段性总结](zh-CN/06-阶段性总结-Prototype-Demo-v1.md) | Phase 1-6 retrospective and current capability status |
| [07 Full Capability Invocation 下一阶段计划](zh-CN/07-下一阶段计划-Full-Capability-Invocation.md) | Phase 7 Capability Invocation Matrix v1 |
| [中文文档归档](zh-CN/archive/README.md) | Historical / superseded docs preserved for traceability |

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

| Document | Role |
| --- | --- |
| [00 Overview](en/00-overview.md) | General project overview |
| [01 Architecture](en/01-architecture.md) | Earlier architecture reference |
| [02 Data Foundation](en/02-data-foundation.md) | Data foundation reference |
| [03 Agent / Runtime Pipeline](en/03-agent-pipeline.md) | Agent runtime reference |
| [04 Secure Pipeline](en/04-secure-pipeline.md) | Secure pipeline reference |
| [05 Demo Guide](en/05-demo-guide.md) | Earlier demo guide |
| [06 Development Guide](en/06-development-guide.md) | Development guide |
| [07 Dynamic REG Design](en/07-dynamic-reg-design.md) | Dynamic REG reference |

## Historical Notes

Legacy top-level notes under `docs/` are retained for traceability:

- [00_project_structure.md](00_project_structure.md)
- [05_data_foundation.md](05_data_foundation.md)
- [06_multilingual_strategy.md](06_multilingual_strategy.md)
- [07_secure_pipeline.md](07_secure_pipeline.md)

For the current project status, start from [zh-CN/README.md](zh-CN/README.md).

