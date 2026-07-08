# Full Pipeline Ablation Evaluation

This folder contains the run-oriented full-pipeline ablation evaluator.

Run the default reproducible LLM-enabled mock evaluation:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

Quick smoke run:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock --max-cases 5 --no-write
```

The evaluator reuses the 300 SAFE-Router reference scenarios. Because those cases only define routing expectations, the full-pipeline score is a proxy made from SAFE-Router reference accuracy plus downstream handoff contracts for 4A, 4B, 4C, risk assessment, LLM Agent Brain, evidence bundles, Safety Checker, HITL, and final gating.

The default result includes a compact `result_summary_table`, `impact_vs_baseline`, and `failure_diagnostics` so the main component losses can be inspected without enabling full case-level output.
