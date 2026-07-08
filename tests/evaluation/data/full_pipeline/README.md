# Full Pipeline Evaluation Data

Preferred independent end-to-end functional result:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_results.json
```

Generate it with:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
```

Input oracle cases:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl
```

This result does not use SAFE-Router reference cases. It runs normal input
scenarios through the whole pipeline and reports only the final pipeline
input/output metric:

```text
end_to_end_summary.normal_input_output_accuracy
end_to_end_summary.strict_pass_rate
```

Current mock-LLM independent functional summary:

| Metric | Value |
| --- | ---: |
| end_to_end_summary.normal_input_output_accuracy | 0.8854 |
| end_to_end_summary.strict_pass_rate | 0.6667 |

Historical router-grounded ablation result:

```text
tests/evaluation/data/full_pipeline/full_pipeline_ablation_results.json
```

Generate it with:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

The result uses the 300 SAFE-Router scenarios as the reference set. The reported `overall_accuracy` is a full-flow proxy based on expected routing fields and module handoff contracts; it is not a real-world emergency response accuracy claim.

Current mock-LLM 300-scenario summary:

| Method | Overall accuracy | Drop vs baseline | Strict pass rate |
| --- | ---: | ---: | ---: |
| Full-Pipeline_LLM-enabled | 0.9290 | 0.0000 | 0.6733 |
| no Stage-1 LLM | 0.8576 | 0.0714 | 0.0000 |
| no Semantic Adapter | 0.7862 | 0.1429 | 0.0000 |
| no SAFE-Router | 0.5700 | 0.3590 | 0.0000 |
| no 4A rule filter | 0.8710 | 0.0581 | 0.0000 |
| no 4B evidence grounding | 0.8324 | 0.0967 | 0.0000 |
| no 4C dynamic state | 0.8855 | 0.0436 | 0.1367 |
| no risk assessment | 0.8576 | 0.0714 | 0.0000 |
| no Agent Brain LLM | 0.8576 | 0.0714 | 0.0000 |
| no Agent Brain | 0.5248 | 0.4043 | 0.0000 |
| no action evidence bundle | 0.8757 | 0.0533 | 0.0000 |
| no Safety Checker | 0.8379 | 0.0912 | 0.0000 |
| no HITL gate | 0.8443 | 0.0848 | 0.0000 |
| no final response | 0.8640 | 0.0650 | 0.0000 |

The result JSON also includes:

```text
result_summary_table
impact_vs_baseline
failure_diagnostics
category_breakdown
```
