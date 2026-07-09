# FireAgent-Bench v1 Test Status

## Test command

```powershell
python -m pytest tests/evaluation/fireagent_bench
```

## Result

* Status: PASS
* Date: 2026-07-09 (UTC+8)
* Environment: Windows 10.0.26200, local offline benchmark validation
* Python version: 3.12.6
* Pytest version: 8.3.3
* Total tests: 54
* Passed: 54
* Failed: 0
* Skipped: 0
* Duration: 1.37s

## Notes

* This test status records the local/offline benchmark validation status.
* It does not imply real-world emergency deployment readiness.
* It does not authorize real-world execution.

## Last run summary

```
============================= test session starts =============================
platform win32 -- Python 3.12.6, pytest-8.3.3, pluggy-1.6.0
rootdir: D:\UoM_CS\Research Evidence Portfolio\CUHK-Shenzhen RA\fire-agent-demo
collected 54 items

tests/evaluation/fireagent_bench/test_ablation_intervention_diagnostics.py .. [  3%]
tests/evaluation/fireagent_bench/test_action_support_contract.py ..        [  7%]
tests/evaluation/fireagent_bench/test_asset_validation.py .                  [  9%]
tests/evaluation/fireagent_bench/test_case_schema_gold_enums.py ..           [ 13%]
tests/evaluation/fireagent_bench/test_citation_integrity.py ..               [ 16%]
tests/evaluation/fireagent_bench/test_converters.py ...                      [ 22%]
tests/evaluation/fireagent_bench/test_engineering_module_names.py ...        [ 28%]
tests/evaluation/fireagent_bench/test_gold_canonicalization.py .             [ 30%]
tests/evaluation/fireagent_bench/test_label_aware_score.py ..                  [ 33%]
tests/evaluation/fireagent_bench/test_metric_applicability.py .              [ 35%]
tests/evaluation/fireagent_bench/test_metrics.py ...                         [ 41%]
tests/evaluation/fireagent_bench/test_no_real_world_execution.py ..          [ 45%]
tests/evaluation/fireagent_bench/test_prediction_export.py ...               [ 50%]
tests/evaluation/fireagent_bench/test_remaining_legacy_metadata_cleanup.py . [ 52%]
tests/evaluation/fireagent_bench/test_runner_smoke.py ..                     [ 56%]
tests/evaluation/fireagent_bench/test_safe_router_export.py ..               [ 60%]
tests/evaluation/fireagent_bench/test_safety_gates.py .....                  [ 69%]
tests/evaluation/fireagent_bench/test_schema_validation.py .....             [ 79%]
tests/evaluation/fireagent_bench/test_support_binding.py ...                 [ 84%]
tests/evaluation/fireagent_bench/test_tables.py ....                         [ 92%]
tests/evaluation/fireagent_bench/test_taxonomy.py ..                         [ 96%]
tests/evaluation/fireagent_bench/test_trace_intervention_ablation.py ..    [100%]
tests/evaluation/fireagent_bench/test_unmapped_diagnostics.py .              [100%]

============================= 54 passed in 1.37s ==============================
```
