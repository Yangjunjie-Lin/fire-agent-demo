# 中文文档索引

以下八份文档组成唯一 canonical 中文项目叙事，并与 `docs/en/` 的英文结构对等。

| 顺序 | 文档 | 用途 |
| --- | --- | --- |
| 0 | [项目概览](00-项目概览.md) | 目标、范围与固定安全边界 |
| 1 | [系统架构](01-系统架构.md) | 权威链、物理分层与不变量 |
| 2 | [数据与资源基础](02-数据与资源基础.md) | 数据/资源生命周期与离线控制面 |
| 3 | [模块与代码映射](03-模块与代码映射.md) | 精确 package、入口、contract、测试、Schema 和 config |
| 4 | [运行与测试](04-运行与测试.md) | canonical CLI 与验证命令 |
| 5 | [评估与复现](05-评估与复现.md) | assurance、benchmark、baseline 与研究表述边界 |
| 6 | [演示与汇报指南](06-演示与汇报指南.md) | 安全的离线演示 |
| 7 | [资源配置与大规模实验](07-资源配置与大规模实验.md) | resource bundle、runtime config 与离线实验 |

详细评测协议保留在 [evaluation/](evaluation/README.md)。技术设计说明见 [`../design/`](../design/) 与 [`../control-planes/`](../control-planes/)；中文对等目录为 [`design/`](design/) 与 [`control-planes/`](control-planes/)。架构演进历史只在 [`../research/architecture-evolution-history.md`](../research/architecture-evolution-history.md) 中保留。

三套评估平面所有权：[`../design/three-evaluation-planes.md`](../design/three-evaluation-planes.md)。
在线模型接入设计：[`design/在线模型接入与能力评估.md`](design/在线模型接入与能力评估.md)。

本项目不训练或微调基础大语言模型。`real_world_execution_allowed=false`、`allow_persist=false`，development gate 中 `paid_api_calls=0`。
