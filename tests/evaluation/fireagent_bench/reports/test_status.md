# FireAgent-Bench test status

| Field | Value |
| --- | --- |
| Status | **passed** |
| Date | 2026-07-10 |
| Python | 3.12.6 |
| Pytest | 8.3.3 |
| Total tests | 91 |
| Passed | 91 |
| Failed | 0 |
| Skipped | 0 |
| Duration | ~7.4s (local mock suite) |

## Notes

- Artifact consistency tests verify synchronization across case files, JSON results, tables, README and paper-style report.
- Official seed_curated artifacts live under `results/seed_curated/` (50 cases).
- Paper-style report reads required JSON artifacts and fails loudly on missing files or fields.
- P1.2 evaluation artifact consistency repair completed on branch `evaluation/benchmark-v1`.

## Regeneration commands (seed_curated)

```powershell
$env:PYTHONPATH="src"
python scripts/evaluation/fireagent_bench/compare_methods.py `
  --cases tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl `
  --llm-mode mock `
  --output-dir tests/evaluation/fireagent_bench/results/seed_curated `
  --reports-dir tests/evaluation/fireagent_bench/reports/tables/seed_curated `
  --save-predictions
python scripts/evaluation/fireagent_bench/validate_evidence_assets.py `
  --predictions tests/evaluation/fireagent_bench/results/seed_curated/full_system_mock_predictions.json `
  --output tests/evaluation/fireagent_bench/results/seed_curated/evidence_asset_validation.json
python scripts/evaluation/fireagent_bench/build_supplemental_tables.py
python scripts/evaluation/fireagent_bench/build_paper_report.py
```
