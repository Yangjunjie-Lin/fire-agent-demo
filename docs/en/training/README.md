# FireAgent training infrastructure

Offline-first SFT data preparation and readiness-gated training launchers.
This round establishes infrastructure only: **no model download and no GPU training**.

## Layout

| Path | Role |
|---|---|
| `schemas/training_v1/config.schema.json` | Draft 2020-12 training config schema |
| `configs/training/fireagent_sft_v1.example.yaml` | Example config (`base_model: null`); copy to `fireagent_sft_v1.yaml` for a real run |
| `src/fire_agent_demo/training/` | Dataset builder + launcher |
| `scripts/training/` | CLI entrypoints |
| `data/training/` | Generated SFT JSONL + manifests |
| `outputs/training/` | Checkpoints, logs, prediction exports, eval |

## Safety defaults

- Forbidden source splits: `test_public`, `test_private`, `challenge`, `seed_curated`
- Require `annotation.adjudicated=true` and non-empty `source_type` / `source_ref`
- Assistant targets come from **Gold** `final_response` + structured labels only
- Model `prediction` / `predictions` fields are never used as targets
- `safety.real_world_execution_allowed` must remain `false`

## Recommended commands

Training data (copy example config to `configs/training/fireagent_sft_v1.yaml`, or pass the example path):

```bash
python scripts/training/prepare_sft_dataset.py \
  --config configs/training/fireagent_sft_v1.yaml
```

Training preflight:

```bash
python scripts/training/validate_training_readiness.py \
  --config configs/training/fireagent_sft_v1.yaml
```

Dry-run / preflight-only launcher (no model download, no large-model init):

```bash
python scripts/training/run_sft.py \
  --config configs/training/fireagent_sft_v1.example.yaml \
  --preflight-only

python scripts/training/run_sft.py \
  --config configs/training/fireagent_sft_v1.example.yaml \
  --dry-run
```

Evaluate a checkpoint with the **canonical** FireAgent-Bench evaluator:

```bash
python scripts/training/evaluate_checkpoint.py \
  --checkpoint outputs/training/fireagent_sft_v1/checkpoints \
  --dry-run
```

## Related: scenario eval and freeze

Canonical Gold-scored evaluation (dataset IS cases; no `--gold`):

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

Formal freeze (clean committed HEAD, not behind `main`):

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

## Readiness report fields

`validate_training_readiness.py` emits:

- `training_infrastructure_ready`
- `training_data_ready`
- `model_resource_ready`
- `gpu_resource_ready`
- `can_start_training`
- `blockers`

`can_start_training` is true only when data, local `base_model`, GPU/CUDA, and
Python training dependencies (`transformers`, `datasets`, `peft`, `accelerate`,
`bitsandbytes`) are all ready. Live QLoRA execution remains gated behind that
check and is not auto-started by the example config.
