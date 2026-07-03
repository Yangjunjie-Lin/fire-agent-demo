# Smoke Scripts

These scripts provide Layer 1 module-level smoke invocation for the current research prototype.

They are safe by default:

- no real-world emergency execution
- no production dispatch
- no real sensor connection
- no automatic ingestion
- no processed asset writes
- no full benchmark / scenario matrix / ablation execution
- no LLM by default

## Examples

```powershell
python scripts/smoke/01_smoke_capability_map.py
python scripts/smoke/03_smoke_data_browser_readonly.py
python scripts/smoke/04_smoke_offline_knowledge_dryrun.py
python scripts/smoke/05_smoke_evaluation_preview.py
python scripts/smoke/07_smoke_full_system_walkthrough.py --no-runtime-write
```

