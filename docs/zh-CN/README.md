# 中文文档索引

本目录是当前中文 canonical documentation 入口。主线文档已压缩为 `README + 00 + 01 + 02 + 03`，历史阶段稿保存在 [archive/old_phase_docs/](archive/old_phase_docs/)。

## 当前里程碑

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

当前阶段完成的是 safe-by-default 的系统集成闭环，而不是所有模块的真实完整启用。本项目是 research prototype，不是生产消防指挥系统，也不授权真实世界应急执行。

## 推荐阅读路径

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 项目目标、当前状态、已实现 / preview / disabled 范围 |
| 1 | [01 系统架构](01-系统架构.md) | Admin facade、online flow、read-only / dry-run / preview layer |
| 2 | [02 方法论与创新点](02-方法论与创新点.md) | Rule-Evidence-State Fusion、Dynamic REG、GraphRAG-ready evidence、HITL |
| 3 | [03 运行测试与下一步计划](03-运行测试与下一步计划.md) | 能力状态、模块映射、demo route、测试、安全边界、Phase 7 |

## 推荐 Demo Route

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

## 三层脚本结构

- `scripts/smoke/`: module-level smoke invocation
- `scripts/integration/`: cross-module link checks
- `scripts/full_system/`: safe full-system walkthrough wrappers
- `scripts/legacy/`: historical script path notes

## 安全边界

- `research_demo_only=True`
- `real_world_execution_allowed=False`
- `allow_llm=False` by default
- `allow_persist=False`
- `automatic_ingestion_performed=False`
- `processed_assets_modified=False`
- admin approval is demo workflow state only
- real-world emergency execution is forbidden

## Archive

[archive/README.md](archive/README.md) 是唯一 archive index。旧阶段文档在 [archive/old_phase_docs/](archive/old_phase_docs/) 中保留用于 traceability，不作为当前推荐阅读路径。
