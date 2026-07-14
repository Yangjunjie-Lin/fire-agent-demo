# FireAgent-Bench v1

Canonical fixed assets for FireAgent-Bench v1. Path defaults live in
`fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths`.

## Layout

```text
benchmarks/fireagent_bench_v1/
├── cases/
│   ├── dev.jsonl                      # 300
│   ├── test_public.jsonl              # 12
│   ├── challenge.jsonl                # 10
│   ├── seed_curated.jsonl             # 50
│   └── legacy_internal_aggregate.jsonl # 322 (internal aggregate; not external holdout)
├── annotation/
│   ├── guidelines.md
│   └── protocol.md
└── README.md
```

## Case counts

| Split | Count | Role |
|---|---:|---|
| `dev` | 300 | SAFE-Router development / regression |
| `test_public` | 12 | Public full-pipeline comparison |
| `challenge` | 10 | Dynamic-state / safety stress |
| `seed_curated` | 50 | Dense manually curated seed (synthetic/template-based/single-curator) |
| `legacy_internal_aggregate` | 322 | Internal aggregate of existing splits; **not** external generalization |

`cases/legacy_internal_aggregate.jsonl` is a **frozen** canonical snapshot.
Normal evaluation runs must not overwrite it; regenerable aggregates belong under
`outputs/fireagent_bench_v1/legacy_internal_aggregate/aggregated_cases.jsonl`.

## Related locations

| Kind | Path |
|---|---|
| Schemas | `schemas/fireagent_bench_v1/` |
| Regenerable outputs | `outputs/fireagent_bench_v1/` |
| Paper artifacts | `artifacts/fireagent_bench_v1/paper/` |
| Archive | `artifacts/fireagent_bench_v1/archive/` |
| Docs (EN) | `docs/en/evaluation/fireagent_bench/` |
| Scripts | `scripts/evaluation/fireagent_bench/` |

## Naming note

The former name `external_holdout` (legacy path) is `legacy_internal_aggregate`.
Do not claim external holdout generalization for that split.
