# Reproducibility

## Offline mock reproduction (default)

```powershell
$env:PYTHONPATH="src"
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
```

Deprecated alias (prints a warning and forwards):

```powershell
python scripts/evaluation/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
```

This regenerates seed_curated mock predictions/metrics, supplemental tables, paper-style report, interop bundles, and module-track reports. It does **not** call paid LLM APIs.

## Manifest binding

Each reproduction writes:

`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`

Fields: commit SHA, dataset SHA, corpus SHA, config SHA, model, method, seed, timestamp, environment, schema version.

## Gold isolation

- Runner Bundle (`artifacts/firebench_interop_v1/runner_*`) contains inputs only — no gold.
- Evaluator Bundle contains gold separately.
- Prediction generation must not read gold labels.

## Real LLM experiments (manual; do not auto-run)

```powershell
$env:PYTHONPATH="src"
# Requires user-provided API keys and explicit budget approval.
python scripts/evaluation/fireagent_bench/run_fireagent_bench.py `
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl `
  --method full_system `
  --llm-mode api `
  --output outputs/fireagent_bench_v1/seed_curated/full_system_api_predictions.json
```

Do not tune on private test. Do not promote mock scores into paper tables.

## Split naming

| Name | Meaning |
|---|---|
| seed_curated | synthetic/template-based, single-curator development seed |
| legacy_internal_aggregate | formerly called external_holdout (legacy path name); internal aggregate, not external generalization |
| SAFE-Router 300-case set | development/regression only |
| future: dev / validation / test_public / test_private / expert_adjudicated / adversarial / temporal_dynamic | planned formal splits |
