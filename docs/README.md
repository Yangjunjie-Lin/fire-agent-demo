# Documentation

This directory is the navigation hub for the current **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype.

The Chinese methodology documents are the most complete current research narrative. English documents are lightly synchronized for overview, architecture, and demo usage.

## English

| Document | Role |
| --- | --- |
| [00 Overview](en/00-overview.md) | Current status, scope, safety boundary, and recommended showcase |
| [01 Architecture](en/01-architecture.md) | Rule-Evidence-State Fusion architecture and supporting infrastructure |
| [02 Data Foundation](en/02-data-foundation.md) | Offline data assets, 4A / 4B / 4C foundation, and static data preparation |
| [03 Agent / Runtime Pipeline](en/03-agent-pipeline.md) | Agent pipeline, Safety Checker, HITL, and final response flow |
| [04 Secure Pipeline](en/04-secure-pipeline.md) | Crypto Auth, Key Management, Audit Layer, and secure wrapper |
| [05 Demo Guide](en/05-demo-guide.md) | Recommended showcase, module demos, and safe demo commands |
| [06 Development Guide](en/06-development-guide.md) | Tests, scripts, branch workflow, and repository hygiene |
| [07 Dynamic REG Design](en/07-dynamic-reg-design.md) | Dynamic REG semantics and state/rule/evidence metadata |

## 中文文档

| 文档 | 作用 |
| --- | --- |
| [00 项目概览](zh-CN/00-项目概览.md) | 当前项目定位、已完成模块、推荐入口和安全边界 |
| [01 系统架构](zh-CN/01-系统架构.md) | 最新四层架构：离线知识、在线融合、安全支撑、评估展示 |
| [02 数据底座](zh-CN/02-数据底座.md) | 4A / 4B / 4C 数据资产与 Static Knowledge Refresh 边界 |
| [03 在线 Agent / Runtime Flow](zh-CN/03-Agent流程.md) | 在线辅助决策流程、evidence bundle、Safety Checker、HITL 和 LLM 边界 |
| [04 安全链路](zh-CN/04-安全链路.md) | Crypto Auth、Audit Layer、Key Management 与 secure showcase |
| [05 Demo 运行指南](zh-CN/05-Demo运行指南.md) | 具体 demo 命令与预期输出 |
| [06 开发指南](zh-CN/06-开发指南.md) | 脚本结构、推荐入口、测试和提交约束 |
| [07 Dynamic REG 设计](zh-CN/07-Dynamic-REG设计.md) | 动态规则-证据-状态融合语义 |
| [08 评估与消融说明](zh-CN/08-评估与消融说明.md) | Scenario Matrix、Ablation Evaluation、指标和限制 |
| [09 方法论整合与研究叙事](zh-CN/09-方法论整合与研究叙事.md) | 当前中文 canonical methodology narrative |
| [10 创新点与模块映射](zh-CN/10-创新点与模块映射.md) | 创新点、模块、demo 和测试映射 |
| [11 阶段性汇报提纲](zh-CN/11-阶段性汇报提纲.md) | Group meeting presentation outline |
| [12 Demo 控制面板与展示路线](zh-CN/12-Demo控制面板与展示路线.md) | Prototype Demo Control Panel、integrated walkthrough 和推荐汇报路线 |
| [13 GraphRAG 证据追踪与融合](zh-CN/13-GraphRAG证据追踪与融合.md) | GraphRAG-ready evidence traceability、evidence bundle、citation audit |
| [14 Prototype Admin Control Panel v2](zh-CN/14-Prototype-Admin-Control-Panel-v2.md) | v2.0 在线事件生命周期总控制台、runtime 记录和 v2 full design 蓝图 |
| [16 Prototype Demo v1 阶段性总结](zh-CN/16-阶段性结束总结-Prototype-Demo-v1.md) | Phase 1-6 safe integration retrospective and current capability status |
| [17 下一阶段计划 Full Capability Invocation](zh-CN/17-下一阶段计划-Full-Capability-Invocation.md) | Phase 7+ capability invocation and systematic end-to-end integration plan |

Recommended Chinese reading order:

```text
00 项目概览
-> 01 系统架构
-> 03 在线 Agent / Runtime Flow
-> 02 数据底座
-> 04 安全链路
-> 08 评估与消融说明
-> 09 方法论整合与研究叙事
-> 10 创新点与模块映射
-> 12 Demo 控制面板与展示路线
-> 14 Prototype Admin Control Panel v2
-> 16 Prototype Demo v1 阶段性总结
-> 17 Full Capability Invocation 下一阶段计划
```

## Recommended Demo Entrypoints

Executable integrated research prototype trace:

```powershell
python scripts/showcase_prototype.py --run integrated
```

Admin full-system walkthrough and control panel v2.0:

```powershell
python scripts/admin/01_admin_control_panel_v2.py
python scripts/admin/01_admin_control_panel_v2.py --version-details
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --full-system-walkthrough `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending `
  --no-runtime-write
```

Top-level methodology summary and registry:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

Module-level demos:

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/34_demo_scenario_matrix.py
```

Static refresh / pipeline dry-run style commands:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

Secure pipeline showcase only:

```powershell
python scripts/showcase_secure_pipeline.py
```

## Historical / Legacy Notes

The following earlier notes are kept for traceability and should not be treated as the current main reading path:

- [00_project_structure.md](00_project_structure.md)
- [05_data_foundation.md](05_data_foundation.md)
- [06_multilingual_strategy.md](06_multilingual_strategy.md)
- [07_secure_pipeline.md](07_secure_pipeline.md)

For the current methodology, use the Chinese `00` to `14` documents plus the dedicated evidence traceability and admin control panel notes.
