# 评估文档索引（中文）

本目录为评估相关中文入口。FireAgent-Bench v1 的详细协议、复现步骤与模块轨道路径目前以英文文档为主。

## 英文文档（当前主文档）

详见：[`docs/en/evaluation/fireagent_bench/`](../../en/evaluation/fireagent_bench/README.md)

主要包括：

- 复现与清单：`reproducibility.md`
- 模块级评估：`module_level_evaluation.md`
- 研究主张与证据：`research_claims_and_evidence.md`
- 互操作协议：`firebench_interop_v1.md`
- 论文实验协议：`paper_experiment_protocol.md`
- 就绪门控：`top_tier_readiness_gate.md`

## 规范路径（与英文一致）

| 资源 | 路径 |
|---|---|
| Cases | `benchmarks/fireagent_bench_v1/cases/` |
| Schemas | `schemas/fireagent_bench_v1/` |
| Outputs | `outputs/fireagent_bench_v1/` |
| Paper artifacts | `artifacts/fireagent_bench_v1/paper/` |
| Annotation | `benchmarks/fireagent_bench_v1/annotation/` |

## 命名说明

历史上曾使用 `external_holdout`（legacy path）命名；现统一为 `legacy_internal_aggregate`。
该集合是内部聚合，**不是**外部泛化 holdout。

## 说明

当前本目录仅提供索引；完整评估说明以英文文档为准（English-only for detailed FireAgent-Bench docs）。
