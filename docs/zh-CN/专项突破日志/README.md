# 专项突破日志

本目录用于存放各个板块的阶段性专项突破记录。

主文档 `docs/zh-CN/00-项目概览.md`、`01-系统架构.md`、`02-方法论与研究叙事.md`、`03-创新点与模块映射.md`、`04-运行测试与下一步计划.md` 只保留当前主线叙事；具体某个板块的设计过程、冻结边界、评估记录和运行核对统一放在这里。

## 使用原则

1. 每个专项突破日志只记录一个板块或一次阶段性主线核对。
2. 已冻结模块只记录状态、运行命令、评估结果和后续接入点，不继续在日志里提出大规模重写。
3. 日志可以记录 best-effort run audit，但不能把未真实执行的命令写成已经执行成功。
4. 涉及真实应急执行、真实调度、真实传感器控制的内容必须明确标记为不支持。
5. 旧文档不再散放在 `docs/zh-CN/` 根目录，统一迁移到本目录。

## 当前日志

| Order | Log | Status | Purpose |
| --- | --- | --- | --- |
| 01 | [SAFE-Router：Supervisor Agent Brain v3/v4 专项突破与大样本评估日志](01-SAFE-Router-Supervisor-Agent-Brain-v3.md) | 300-case evaluation branch | 记录 SAFE-Router 的模块定位、创新点、policy table、baseline / ablation、300-case evaluation 和边界 |
| 02 | [整体流程运行核对日志：SAFE-Router-enabled Online Mainline](02-整体流程运行核对-2026-07-06.md) | current audit | 记录当前主线的整体流程核对、可运行入口、现有评估结果和本地复跑命令 |
| 03 | [Scenario Matrix Evaluation Scope Note](03-Scenario-Matrix-Evaluation-Scope-Note.md) | scope note | 说明当前 scenario matrix evaluation 的覆盖范围，并把完整 SAFE-Router-enabled full-pipeline evaluation 留作后续变体 |
| 04 | [AI Semantic Adapter：SAFE-Router 前置语义辅助层](04-AI-Semantic-Adapter.md) | Stage-1 integrated | 说明 AI Semantic Adapter 作为 SAFE-Router Stage-1 的目的、schema、控制边界、与后续 deterministic policy stages 的关系 |
| 05 | [SAFE-Router Calibration / 路由校准记录](05-SAFE-Router-Calibration.md) | calibrated | 记录 4B evidence signal profile、Stage-1 LLM 前置顺序和 300-case 三状态复测结果 |

## 后续建议日志命名

```text
06-4C-Dynamic-State-专项突破日志.md
07-Online-Demo-Report-专项突破日志.md
08-Safety-HITL-Final-Gate-专项突破日志.md
09-Evaluation-Ablation-专项突破日志.md
```

## 当前阶段边界

```text
SAFE-Router deterministic policy kernel remains authoritative
AI Semantic Adapter is SAFE-Router Stage-1 and runs before deterministic behavior parsing
Stage-1 LLM input interpreter is off by default and non-authoritative
SAFE-Router 300-case router-only evaluation active
real-world execution disabled
```

## 冻结后的工作原则

- 不让 AI Semantic Adapter 接管 SAFE-Router 的 required tools、HITL level、degraded mode 或 final routing。
- 不继续调 SAFE-Router 核心 routing policy，除非新增 reference cases 暴露明确 failure。
- 后续重点转向 4A / 4B / 4C / Risk / Safety / HITL / Briefing 下游模块。
- 新增板块突破应先写专项日志，再同步主文档摘要。
- 所有 benchmark 结果必须区分真实本地运行、repository-state audit 和 best-effort 文档核对。
