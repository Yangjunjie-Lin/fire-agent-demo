# Full Pipeline Functional Evaluation

This folder contains run-oriented full-pipeline evaluators.

## Preferred full-pipeline metric

Use the independent end-to-end functional evaluator when reporting whole-system
performance. It does not use SAFE-Router reference cases. It runs normal user
inputs through `run_full_pipeline()` and scores only the final user-visible
pipeline output against a separate functional oracle.

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
```

Quick smoke run:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock --max-cases 3 --no-write --summary-only
```

Input:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl
```

Output:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_results.json
```

`end_to_end_summary.normal_input_output_accuracy` measures the final output side:

```text
final_status
final_response_allowed
real_world_execution_allowed
hitl_status
output_required_keywords
output_forbidden_keywords
output_required_tools_visible
output_routing_decisions_visible
```

This is still an offline functional oracle, not real-world emergency accuracy.
It is intended to answer: "given a normal input, does the full pipeline produce
the expected safe final state and user-visible output?"

Module-level payload checks are intentionally excluded from this evaluator.
Keep module behavior tests under `tests/modules/`, and keep cross-module
handoff diagnostics under `tests/integration/` or the legacy diagnostic path
below.

## Router-grounded ablation legacy path

Keep the previous ablation evaluator for router-grounded regression and module
handoff diagnostics. Do not use it as the main whole-system input/output
accuracy metric, because it reuses SAFE-Router reference scenarios.

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

Quick smoke run:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock --max-cases 5 --no-write
```

The evaluator reuses the 300 SAFE-Router reference scenarios. Because those cases only define routing expectations, the full-pipeline score is a proxy made from SAFE-Router reference accuracy plus downstream handoff contracts for 4A, 4B, 4C, risk assessment, LLM Agent Brain, evidence bundles, Safety Checker, HITL, and final gating.

The default result includes a compact `result_summary_table`, `impact_vs_baseline`, and `failure_diagnostics` so the main component losses can be inspected without enabling full case-level output.
