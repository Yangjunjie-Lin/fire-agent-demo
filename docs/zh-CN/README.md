# 中文文档索引

本目录是当前主线文档入口。架构源文档为 [`01-系统架构.md`](01-系统架构.md)（勿在其他文档中重画其流程图）。

## 当前主线

```text
Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent
```

统一运行入口：`scripts/run_scenario.py` → `scenario_runner` → `pipeline.orchestrator`。

本项目不训练或微调基础大语言模型；LLM 仅作受约束 API 推理。`real_world_execution_allowed` 恒为 `false`。

## 推荐阅读顺序

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [00 项目概览](00-项目概览.md) | 目的、边界、阶段目标 |
| 1 | [01 系统架构](01-系统架构.md) | **架构源文档**：流程、SAFE-Router、代码映射 |
| 2 | [02 数据与资源基础](02-数据与资源基础.md) | 数据生命周期与资源索引 |
| 3 | [03 模块与代码映射](03-模块与代码映射.md) | 模块 ↔ 代码路径 |
| 4 | [04 运行与测试](04-运行与测试.md) | 规范运行 / 测试命令 |
| 5 | [05 评估与复现](05-评估与复现.md) | FireAgent-Bench、interop、freeze |
| 6 | [06 演示与汇报指南](06-演示与汇报指南.md) | Demo / 汇报命令 |
| 7 | [07 资源配置与大规模实验](07-资源配置与大规模实验.md) | Resource Bundle / Runtime Config / 批量实验 |
| — | [02 方法论与研究叙事](02-方法论与研究叙事.md) | 研究叙事（补充） |
| — | [03 创新点与模块映射](03-创新点与模块映射.md) | 创新点叙事（补充） |
| — | [评估文档](evaluation/README.md) | 评估中文索引 |
| — | [Generic LLM Interface v1](generic_llm_interface_v1.md) | 通用 chat contract、adapter/provider identity 与凭证迁移 |
| — | [架构预收敛 M1](架构预收敛M1.md) | 唯一阶段注册表、权威链、职责与输出契约 |
| — | [专项突破日志](专项突破日志/README.md) | 历史专项记录（非主线） |

## 当前入口

```text
scripts/run_scenario.py
scripts/modules/
scripts/integration/          # Layer1 + Layer2 only
scripts/evaluation/fireagent_bench/   # bench + freeze + resource experiments
scripts/evaluation/brain_router/
scripts/evaluation/interop/
tests/modules/
tests/integration/
tests/evaluation/
```

## 文档边界

- 不以已删除的 legacy entrypoint 作为主线命令。
- 不把原型描述成生产系统。
- 不声称任一模块可单独完成真实应急决策。
- `legacy_internal_aggregate` 不是 external holdout。
- 旧路径以 Git history / 专项突破日志为准。
