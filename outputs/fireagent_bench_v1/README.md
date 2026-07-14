# FireAgent-Bench v1 outputs

Regenerable evaluation outputs for FireAgent-Bench v1. These files are produced
by scripts under `scripts/evaluation/fireagent_bench/` and are generally
gitignored (except this README).

## Layout

```text
outputs/fireagent_bench_v1/
├── seed_curated/                 # dense 50-case seed runs
├── legacy_public/                # test_public / public legacy runs
└── legacy_internal_aggregate/    # internal aggregate (not external holdout)
```

## Regeneration

```powershell
$env:PYTHONPATH="src"
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
```

Paper-facing compact reports/tables/manifests are written to
`artifacts/fireagent_bench_v1/paper/`, not here.

## Naming note

`legacy_internal_aggregate` replaces the legacy path name `external_holdout`.
Do not report it as external generalization.
