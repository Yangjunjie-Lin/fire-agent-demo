# Integration Scripts

These scripts provide Layer 2 cross-module integration checks for safe links that already exist in the admin facade.

They do not run full benchmark, scenario matrix execution, ablation execution, offline ingestion, crawler/scheduler workflows, or real-world execution.

## Examples

```powershell
python scripts/integration/01_online_to_data_browser.py
python scripts/integration/02_online_to_evaluation.py
python scripts/integration/03_offline_to_data_browser.py
python scripts/integration/04_offline_to_evaluation.py
python scripts/integration/05_evaluation_to_versioned_summary.py
```

