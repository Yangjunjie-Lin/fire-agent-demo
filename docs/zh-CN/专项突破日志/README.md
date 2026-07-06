# 专项突破日志

本目录用于存放各个板块的阶段性专项突破记录。

主文档 `docs/zh-CN/00-项目概览.md`、`01-系统架构.md`、`02-方法论与创新点.md`、`03-运行测试与下一步计划.md` 只保留当前主线叙事；具体某个板块的设计过程、冻结边界、评估记录和运行核对统一放在这里。

## 使用原则

1. 每个专项突破日志只记录一个板块或一次阶段性主线核对。
2. 已冻结模块只记录状态、运行命令、评估结果和后续接入点，不继续在日志里提出大规模重写。
3. 日志可以记录 best-effort run audit，但不能把未真实执行的命令写成已经执行成功。
4. 涉及真实应急执行、真实调度、真实传感器控制的内容必须明确标记为不支持。
5. 旧文档不再散放在 `docs/zh-CN/` 根目录，统一迁移到本目录。

## 当前日志

| Order | Log | Status | Purpose |
| --- | --- | --- | --- |
| 01 | [SAFE-Router：Supervisor Agent Brain v3 专项突破日志](01-SAFE-Router-Supervisor-Agent-Brain-v3.md) | frozen | 记录 SAFE-Router 的模块定位、创新点、policy table、评估方式和冻结边界 |
| 02 | [整体流程运行核对日志：SAFE-Router-enabled Online Mainline](02-整体流程运行核对-2026-07-06.md) | current audit | 记录当前分支的整体流程核对、可运行入口、现有评估结果和本地复跑命令 |

## 后续建议日志命名

```text
03-4B-Evidence-Grounding-专项突破日志.md
04-4C-Dynamic-State-专项突破日志.md
05-Online-Demo-Report-专项突破日志.md
06-Safety-HITL-Final-Gate-专项突破日志.md
07-Evaluation-Ablation-专项突破日志.md
```

## 当前阶段边界

```text
SAFE-Router module frozen
online demo mainline enhancement active
core architecture not rewritten
real-world execution disabled
```
