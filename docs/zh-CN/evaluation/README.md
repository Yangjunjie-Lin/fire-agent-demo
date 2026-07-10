# 评估文档索引（中文）

本目录为评估相关中文入口。FireAgent-Bench v1 的详细协议、复现步骤与模块轨道路径目前以英文文档为主。

## 英文文档（当前主文档）

详见：[`docs/en/evaluation/fireagent_bench/`](../../en/evaluation/fireagent_bench/README.md)

主要包括：

- 复现与清单：`reproducibility.md`
- 模块级评估：`module_level_evaluation.md`
- 研究主张与证据：`research_claims_and_evidence.md`
- 互操作协议：`firebench_interop_v1.md`
- 外部 baseline 比较：`external_baseline_comparison.md`
- 论文实验协议：`paper_experiment_protocol.md`
- 就绪门控：`top_tier_readiness_gate.md`

## 外部 baseline IO 比较（摘要）

正式比较链路：

```text
input_cases.jsonl
→ 各系统独立推理
→ firebench-interop-v1 prediction JSONL
→ 同一 schema 校验与 evaluator
→ comparison report
```

要点：

1. 主项目定义 benchmark、schema、evaluator；外部仓库实现 baseline。
2. 两边仅通过 JSONL 交互；外部系统不得 import `fire_agent_demo`。
3. 正式输入为 `input_cases.jsonl`（白名单字段 + 不透明 `FBPUB_######` case ID）；正式输出为 prediction JSONL。
4. FireAgent 原生 trace 属于 Track B sidecar，不进入 Track A 公平主分。
5. `seed_curated` 仅用于 smoke/contract；正式公开比较用 `test_public`。
6. 默认 `resource_track=closed_book`；`shared_corpus` 在许可未验证前不得打包分发。
7. 当前为 controlled proxy benchmark，不得直接宣称真实消防决策准确率。
8. `seed_curated` 若仍为单人标注且未 adjudicate，必须在报告中写明限制。
9. Formal/smoke 隔离：`outputs/interop/<split>/formal/` 与 `smoke/`；controlled 需完整 model metadata。
10. 一键入口：`scripts/evaluation/interop/reproduce_controlled_comparison.py --mode formal --model-id mock_offline ...`

配置示例：`configs/experiments/interop_v1_controlled.yaml`  
运行产物建议目录：`outputs/interop/<split>/`

## 规范路径（与英文一致）

| 资源 | 路径 |
|---|---|
| Cases | `benchmarks/fireagent_bench_v1/cases/` |
| Schemas | `schemas/fireagent_bench_v1/` + `schemas/firebench_interop_v1/` |
| Outputs | `outputs/fireagent_bench_v1/`、`outputs/interop/` |
| Paper artifacts | `artifacts/fireagent_bench_v1/paper/` |
| Annotation | `benchmarks/fireagent_bench_v1/annotation/` |

## 命名说明

历史上曾使用 `external_holdout`（legacy path）命名；现统一为 `legacy_internal_aggregate`。
该集合是内部聚合，**不是**外部泛化 holdout，也不得进入正式外部比较主表。

## 说明

完整评估说明以英文文档为准；本页提供中文索引与 IO 比较摘要。
