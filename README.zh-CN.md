# 消防应急智能体 Demo

[English](README.md) | 中文说明

本项目是一个面向消防应急辅助决策的 **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype。

> 本项目仅用于研究演示，不授权任何真实世界应急执行。

## 当前状态

当前里程碑：

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

本阶段完成的是 safe-by-default 的系统集成闭环，不是所有模块的真实完整启用。Admin demo 中，系统不授权真实应急执行，不启动生产调度，不连接真实传感器，不自动入库，不修改 processed assets，LLM 也默认关闭。

项目已经从多个分散 demo 收敛为一个 safe-by-default research prototype。当前叙事重点是把静态规则、GraphRAG-ready evidence、动态现场状态、risk / confidence assessment、Safety Checker / HITL、Constrained LLM briefing、evaluation / ablation 和安全审计支撑设施整合为统一方法论。

已完成能力包括：

- Static Knowledge Refresh Orchestrator v1
- Dynamic REG / Dynamic State DB / Dynamic Tools
- Threshold-triggered event simulation
- Risk / confidence assessment 与 decision-readiness confidence
- Safety Checker / HITL
- Constrained LLM briefing 与 output safety
- Scenario Matrix + Ablation Evaluation
- GraphRAG-ready evidence traceability、evidence bundle 与 citation audit
- Crypto Auth / Audit Layer / Key Management supporting infrastructure
- Prototype Demo Control Panel 与 safe-by-default showcase launcher
- Integrated Prototype Walkthrough v1
- Prototype Admin Control Panel v2.0 / `PrototypeAdminApp`
- Capability Map + Result Envelope
- Data Browser 只读摘要
- Offline Knowledge Flow dry-run adapter
- Evaluation + Ablation preview adapter
- Versioned Evaluation Summary v1
- Admin Full System Walkthrough v1

预览 / dry-run / 禁用状态必须分清：

- Offline Knowledge Flow 只是 dry-run，不运行 crawler / scheduler / ingestion / KG rebuild / processed asset write。
- Evaluation + Ablation 只是 preview，不运行 full benchmark、scenario matrix execution、ablation execution 或 experiment/report database。
- Data Browser 只读资产元数据摘要。
- LLM briefing 是可选层，默认关闭。
- Real-world emergency execution / production dispatch 禁用。

## Current Demo Entry Points / 当前 Demo 入口

当前推荐的阶段性汇报 / retrospective demo 路线是 Admin Full System Walkthrough：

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

重点测试：

```powershell
python -m unittest tests/test_admin_control_panel_v2.py -v
```

`--full-system-walkthrough` 是当前推荐的 demo route。它输出 bounded full-system summary，覆盖 online incident flow、HITL/admin workflow state、read-only Data Browser、offline knowledge dry-run、evaluation preview 和 versioned evaluation summary。

## 旧 showcase 入口仍可用

推荐用 integrated walkthrough 跑一条真正可执行的端到端 trace：

```powershell
python scripts/showcase_prototype.py --run integrated
```

如果要交互式探索登录、事件输入、integrated walkthrough、HITL 审核、Data Browser、offline dry-run、evaluation preview、capability map、full-system walkthrough、runtime 记录和审计追踪，使用 Admin Control Panel v2.0：

```powershell
python scripts/admin/01_admin_control_panel_v2.py
```

也可以非交互式运行一次 admin lifecycle：

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending
```

方法论展示路线和 demo registry 使用：

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

`--run integrated` 会连接当前已有模块，输出一个 deterministic end-to-end prototype trace。它默认不自动入库、不修改 processed assets、不自动调用 LLM，也不授权真实世界执行。

Admin Control Panel v2.0 在 runtime writes 启用时只写 `data/runtime/` 下的运行时事件和审计 JSONL，不写 `data/processed/`，不执行自动离线知识入库，不运行生产调度，也不授权真实世界应急执行。

安全链路专项展示入口是：

```powershell
python scripts/showcase_secure_pipeline.py
```

该命令用于展示 Crypto Auth、Key Management、Audit Layer 和 secure pipeline wrapper，不作为完整 research prototype 的总入口。

## 架构概览

```mermaid
flowchart TD
    A["Scenario input"] --> B["Structured incident"]
    B --> C["Rule matching"]
    B --> D["Evidence retrieval"]
    B --> E["Dynamic State DB / Dynamic Tools"]
    C --> F["Risk / confidence assessment"]
    D --> F
    E --> F
    F --> G["Agent Brain"]
    G --> H["Evidence bundle / citation audit"]
    H --> I["Safety Checker / HITL"]
    I --> L["Deterministic final response"]
    L --> P["Final display / fallback"]
    L -. "optional briefing layer" .-> J["Constrained LLM briefing"]
    J --> K["Output Safety Checker"]
    K --> P

    Q["Admin Control Panel v2.0"] -. "operator / incident / runtime audit" .-> A
    M["Static Knowledge Refresh dry-run"] -. "candidate / review only; no auto ingestion" .-> C
    N["Crypto Auth / Audit / Key Management"] -. "supporting infrastructure" .-> I
    O["Scenario Matrix / Ablation"] -. "evaluation" .-> F
```

## 文档导航

从 [docs/README.md](docs/README.md) 开始阅读。

推荐阅读顺序：

- [项目概览](docs/zh-CN/00-项目概览.md)
- [系统架构](docs/zh-CN/01-系统架构.md)
- [数据底座](docs/zh-CN/02-数据底座.md)
- [在线辅助决策流程](docs/zh-CN/03-Agent流程.md)
- [安全链路](docs/zh-CN/04-安全链路.md)
- [Demo 运行指南](docs/zh-CN/05-Demo运行指南.md)
- [开发指南](docs/zh-CN/06-开发指南.md)
- [Dynamic REG 设计](docs/zh-CN/07-Dynamic-REG设计.md)
- [评估与消融说明](docs/zh-CN/08-评估与消融说明.md)
- [方法论整合与研究叙事](docs/zh-CN/09-方法论整合与研究叙事.md)
- [创新点与模块映射](docs/zh-CN/10-创新点与模块映射.md)
- [阶段性汇报提纲](docs/zh-CN/11-阶段性汇报提纲.md)
- [Demo 控制面板与展示路线](docs/zh-CN/12-Demo控制面板与展示路线.md)
- [GraphRAG 证据追踪与融合](docs/zh-CN/13-GraphRAG证据追踪与融合.md)
- [Prototype Admin Control Panel v2](docs/zh-CN/14-Prototype-Admin-Control-Panel-v2.md)
- [Prototype Demo v1 阶段性总结](docs/zh-CN/16-阶段性结束总结-Prototype-Demo-v1.md)
- [下一阶段计划：Full Capability Invocation](docs/zh-CN/17-下一阶段计划-Full-Capability-Invocation.md)

中文方法论文档是当前最完整的 research narrative canonical version。

## 安全边界

本项目是 research prototype，不是生产级消防指挥系统。

- `real_world_execution_allowed=False` 是有意设计。
- 系统不连接真实调度、BIM、GIS、IoT、传感器或现场执行系统。
- Static Knowledge Refresh 不会自动写入 4A / 4B / 4C processed assets。
- Demo 控制面板默认不修改 processed assets。
- Integrated walkthrough 不修改 processed assets，不执行 automatic ingestion。
- Admin Control Panel v2.0 只写 runtime JSONL 管理记录，不修改 processed assets，不执行 automatic ingestion。
- Admin HITL 审批只代表 demo workflow 状态流转，不确认真实现场事实，也不授权真实应急执行。
- LLM 不生成 evidence id，不新增 unsupported action，不覆盖 Safety Checker，不绕过 HITL，也不授权真实执行。
- Full System Walkthrough 只是 bounded research-demo summary，不是生产 orchestration。

## 开发与测试

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

运行本阶段重点检查：

```powershell
python -m compileall scripts tests
python -m unittest tests/test_integrated_prototype_walkthrough.py
python -m unittest tests/test_admin_control_panel_v2.py
python -m unittest tests/test_script_entrypoints.py
python -m unittest tests/test_prototype_control_panel.py
```

运行完整测试：

```powershell
python -m unittest discover -s tests -v
```

不要提交 `.env`、`.demo_keys/`、私钥、API key、生成的 audit log 或运行时数据库文件。详见 [SECURITY.md](SECURITY.md)。
