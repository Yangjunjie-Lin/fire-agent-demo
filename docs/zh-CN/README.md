# 中文文档索引

本目录是当前中文 canonical documentation 入口。历史阶段稿、旧 demo route 说明和被新文档替代的专题说明已移动到 [archive/](archive/)。

## 当前里程碑

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

当前阶段完成的是 safe-by-default 的系统集成闭环，而不是所有模块的真实完整启用。本项目是 research prototype，不是生产消防指挥系统，也不授权真实世界应急执行。

## Canonical Reading Path

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 当前状态、项目目标、推荐 demo route、限制 |
| 1 | [01 系统架构](01-系统架构.md) | Admin facade、online flow、data layer、evaluation preview 和 deferred capability |
| 2 | [02 方法论与创新点](02-方法论与创新点.md) | Rule-Evidence-State Fusion、Dynamic REG、GraphRAG-ready evidence、Safety-constrained Agent |
| 3 | [03 模块映射与能力地图](03-模块映射与能力地图.md) | Research concept 到 module / capability status 的映射 |
| 4 | [04 Demo 运行与测试指南](04-Demo运行与测试指南.md) | 推荐 demo route、CLI、测试命令、smoke test |
| 5 | [05 安全边界与 HITL](05-安全边界与HITL.md) | Admin approval、HITL、LLM、offline、evaluation 和 forbidden boundary |
| 6 | [06 阶段性总结：Prototype Demo v1](06-阶段性总结-Prototype-Demo-v1.md) | Phase 1-6 retrospective 和当前能力地图 |
| 7 | [07 下一阶段计划：Full Capability Invocation](07-下一阶段计划-Full-Capability-Invocation.md) | Phase 7 Capability Invocation Matrix v1 |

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

`--full-system-walkthrough` 是当前推荐的 integrated demo route。它输出 bounded full-system summary，不执行真实应急动作，不自动 ingestion，不修改 processed assets，不运行 full benchmark / scenario matrix / ablation。

## Script Layers

脚本目录已按三层整理：

- `scripts/smoke/`: module-level smoke invocation
- `scripts/integration/`: cross-module link checks
- `scripts/full_system/`: safe full-system walkthrough wrappers
- `scripts/legacy/`: historical script path notes

示例：

```powershell
python scripts/smoke/01_smoke_capability_map.py
python scripts/integration/05_evaluation_to_versioned_summary.py
python scripts/full_system/01_full_system_walkthrough.py --no-runtime-write
```

## Safety Boundary

当前文档中的所有能力说明都必须遵守：

- `research_demo_only=True`
- `real_world_execution_allowed=False`
- `allow_llm=False` by default
- `allow_persist=False`
- `automatic_ingestion_performed=False`
- `processed_assets_modified=False`
- admin approval is demo workflow state only
- real-world emergency execution is forbidden

## Archive

[archive/README.md](archive/README.md) 记录了旧文档为什么被归档，以及被哪些 canonical 文档替代或总结。归档文档保留历史追踪价值，但不再作为当前项目理解的主入口。
