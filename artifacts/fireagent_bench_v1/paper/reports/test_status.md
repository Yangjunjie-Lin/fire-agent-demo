# Test Status

Machine-generated. Do not hand-edit counts.

| Field | Value |
|---|---|
| HEAD SHA | `0eb570a03bc8992fcfe0f9ff3fbd83c9f6bcbf4e` |
| Branch | `evaluation/benchmark-v1` |
| Timestamp UTC | 2026-07-10T06:39:06.829431+00:00 |
| Source tree clean at start | `False` |
| Dirty paths before run | 30 |
| Changed paths after run | 30 |
| Unexpected changed paths | 14 |
| Exact pytest command | `python -m pytest tests/evaluation/fireagent_bench tests/evaluation/interop tests/evaluation/module_tracks tests/modules/brain_router tests/integration -q` |
| Python | 3.12.6 |
| Pytest | pytest 8.3.3 |
| Total | 240 |
| Passed | 239 |
| Failed | 0 |
| Skipped | 1 |
| Duration (s) | 18.85 |
| Artifact generation result | passed |
| Paid API used | false |
| Real-world execution allowed | false |
| Ahead / behind main | ahead 24 / behind 1 |

## Dirty paths before run

- ` M artifacts/fireagent_bench_v1/paper/manifests/experiment_results.json`
- ` M artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`
- ` M artifacts/fireagent_bench_v1/paper/reports/fireagent_bench_paper_style_report.md`
- ` M artifacts/fireagent_bench_v1/paper/reports/legacy_internal_aggregate_report.md`
- ` M artifacts/fireagent_bench_v1/paper/reports/test_status.md`
- ` M artifacts/firebench_interop_v1/evaluator_seed_curated/experiment_config.json`
- ` M artifacts/firebench_interop_v1/evaluator_seed_curated/gold_labels.jsonl`
- ` M artifacts/firebench_interop_v1/evaluator_seed_curated/manifest.json`
- ` M artifacts/firebench_interop_v1/evaluator_seed_curated/prediction_schema.json`
- ` M artifacts/firebench_interop_v1/runner_seed_curated/corpus_manifest.json`
- ` M artifacts/firebench_interop_v1/runner_seed_curated/experiment_config.json`
- ` M artifacts/firebench_interop_v1/runner_seed_curated/input_cases.jsonl`
- ` M artifacts/firebench_interop_v1/runner_seed_curated/manifest.json`
- ` M artifacts/firebench_interop_v1/runner_seed_curated/prediction_schema.json`
- ` M artifacts/firebench_interop_v1/runner_seed_curated/resource_access_policy.json`
- ` M docs/en/evaluation/fireagent_bench/top_tier_readiness_gate.md`
- ` M scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py`
- ` M scripts/evaluation/interop/build_comparison_report.py`
- ` M scripts/evaluation/interop/evaluate_predictions.py`
- ` M scripts/evaluation/interop/export_runner_bundle.py`
- ` M scripts/evaluation/interop/export_target_predictions.py`
- ` M scripts/evaluation/interop/reproduce_controlled_comparison.py`
- ` M scripts/evaluation/interop/validate_predictions.py`
- ` M scripts/evaluation/write_result_registry.py`
- ` M tests/evaluation/interop/test_interop_io_contract.py`
- `?? artifacts/firebench_interop_v1/evaluator_seed_curated/case_id_map.jsonl`
- `?? scripts/evaluation/fireagent_bench/write_test_status.py`
- `?? src/fire_agent_demo/evaluation/common/`
- `?? src/fire_agent_demo/evaluation/interop/`
- `?? tests/evaluation/interop/test_artifact_freeze.py`

## Unexpected changed paths

- `docs/en/evaluation/fireagent_bench/top_tier_readiness_gate.md`
- `scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py`
- `scripts/evaluation/interop/build_comparison_report.py`
- `scripts/evaluation/interop/evaluate_predictions.py`
- `scripts/evaluation/interop/export_runner_bundle.py`
- `scripts/evaluation/interop/export_target_predictions.py`
- `scripts/evaluation/interop/reproduce_controlled_comparison.py`
- `scripts/evaluation/interop/validate_predictions.py`
- `scripts/evaluation/write_result_registry.py`
- `tests/evaluation/interop/test_interop_io_contract.py`
- `scripts/evaluation/fireagent_bench/write_test_status.py`
- `src/fire_agent_demo/evaluation/common/`
- `src/fire_agent_demo/evaluation/interop/`
- `tests/evaluation/interop/test_artifact_freeze.py`
