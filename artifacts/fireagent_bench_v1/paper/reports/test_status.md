# FireAgent-Bench test status

| Field | Value |
| --- | --- |
| Status | **passed** |
| Date | 2026-07-10 |
| Python | 3.12.6 |
| Pytest | 8.3.3 |
| Total tests (focused suites) | 164 |
| Passed | 164 |
| Failed | 0 |
| Skipped | 0 |
| Duration | ~17.3s |

Suites: `tests/evaluation/fireagent_bench`, `tests/modules/brain_router`, `tests/integration`, `tests/evaluation/module_tracks`, `tests/evaluation/interop`.

## Notes

- Route-first pipeline: SAFE-Router plan precedes selected 4A/4B/4C execution; call-spy tests enforce `call_count=0` for skipped layers.
- `enable_llm=False` is honored by Agent Brain (no paid API on mock/off paths).
- Artifact consistency tests verify synchronization across case files, JSON results, tables, README and paper-style report.
- Official seed_curated artifacts live under `outputs/fireagent_bench_v1/seed_curated/` (50 cases).
- firebench-interop-v1 runner/evaluator bundles exported under `artifacts/firebench_interop_v1/`.
- Gold-isolation test ensures prediction export does not require gold fields.

## Regeneration commands

```powershell
$env:PYTHONPATH="src"
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
```
