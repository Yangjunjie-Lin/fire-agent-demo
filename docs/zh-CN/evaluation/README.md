# 评估文档索引（中文）

本目录为评估相关中文入口。详细协议、复现步骤与模块轨道路径以英文文档为主。

## DeepEval 独立外部评测

[DeepEval External Evaluation v1](deepeval_external_v1.md) 是只读 completed artifacts 的黑盒外部语义与 RAG 评测层，不属于 FireAgent Pipeline，也不替代 FireAgent-Bench。

## FireAgent-Bench 中文薄索引

见 [`fireagent_bench/README.md`](fireagent_bench/README.md)：

- [评估协议](fireagent_bench/评估协议.md)
- [外部基线与 Interop](fireagent_bench/外部基线与Interop.md)
- [模块级评估](fireagent_bench/模块级评估.md)
- [复现与 Artifact-Freeze](fireagent_bench/复现与Artifact-Freeze.md)

## 英文详细文档

[`docs/en/evaluation/fireagent_bench/`](../../en/evaluation/fireagent_bench/README.md)

| 主题 | 英文文档 |
| --- | --- |
| 复现与清单 | `reproducibility.md` |
| 模块级评估 | `module_level_evaluation.md` |
| 研究主张与证据 | `research_claims_and_evidence.md` |
| 互操作协议 | `firebench_interop_v1.md` |
| 外部 baseline | `external_baseline_comparison.md` |
| 论文实验协议 | `paper_experiment_protocol.md` |
| 就绪门控 | `top_tier_readiness_gate.md` |

## 规范路径

| 资源 | 路径 |
| --- | --- |
| Cases | `benchmarks/fireagent_bench_v1/cases/` |
| Schemas | `schemas/fireagent_bench_v1/` + `schemas/firebench_interop_v1/` |
| Outputs | `outputs/fireagent_bench_v1/`、`outputs/interop/` |
| Paper artifacts | `artifacts/fireagent_bench_v1/paper/` |
| Freeze CLI | `scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py` |

## 命名说明

历史上曾使用 `external_holdout` 命名；现统一为 `legacy_internal_aggregate`。该集合是内部聚合，**不是**外部泛化 holdout。
