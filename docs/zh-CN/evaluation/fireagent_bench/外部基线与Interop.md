# 外部基线与 Interop

中文摘要。完整协议见：

- [firebench_interop_v1.md](../../../en/evaluation/fireagent_bench/firebench_interop_v1.md)
- [external_baseline_comparison.md](../../../en/evaluation/fireagent_bench/external_baseline_comparison.md)

## 比较链路

```text
input_cases.jsonl
→ 各系统独立推理
→ firebench-interop-v1 prediction JSONL
→ 同一 schema 校验与 evaluator
→ comparison report
```

要点：主项目定义 benchmark / schema / evaluator；外部仓库实现 baseline，不得 import `fire_agent_demo`。正式公开比较用 `test_public`；`seed_curated` 仅 smoke/contract。

```powershell
python scripts/evaluation/interop/reproduce_controlled_comparison.py --mode formal --model-id mock_offline ...
```

## 命名

`legacy_internal_aggregate` 是内部聚合，**不是** external holdout。
