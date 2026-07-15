# FireAgent-Bench（中文索引）

薄索引：详细内容见英文 [`docs/en/evaluation/fireagent_bench/`](../../../en/evaluation/fireagent_bench/README.md)。

| 中文页 | 对应英文 |
| --- | --- |
| [评估协议](评估协议.md) | `paper_experiment_protocol.md` + README |
| [外部基线与 Interop](外部基线与Interop.md) | `firebench_interop_v1.md` / `external_baseline_comparison.md` |
| [模块级评估](模块级评估.md) | `module_level_evaluation.md` |
| [复现与 Artifact-Freeze](复现与Artifact-Freeze.md) | `reproducibility.md` |

## 规范命令

```bash
python scripts/run_scenario.py --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl --evaluate ...
python scripts/evaluation/fireagent_bench/compare_methods.py --cases ... --agent-brain-mode llm_mock
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml ...
```

`legacy_internal_aggregate` ≠ external holdout。
