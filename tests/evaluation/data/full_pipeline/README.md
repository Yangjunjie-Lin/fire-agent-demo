# Full Pipeline Evaluation Data

This directory holds input oracle cases and fixed test fixtures only. Normal
evaluation runs must not write results here.

Input oracle cases:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl
```

Run the engineering end-to-end functional evaluator:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
```

Default machine-generated outputs:

```text
outputs/evaluation/full_pipeline/end_to_end_functional_results.json
outputs/evaluation/full_pipeline/end_to_end_functional_summary.md
```

The JSON records `case_source`, `case_file_sha256`, evaluated case counts, and
safety boundaries. The Markdown summary is generated from the same payload.
`max_cases=0` is a valid zero-case evaluation, while negative values are
invalid. JSON and Markdown output parent directories are created independently.
Repository-external case files are identified as `external:<filename>` and by
`case_file_sha256`; machine absolute paths are not written to the result
payload.

This evaluator does not use SAFE-Router reference cases. It reports
`end_to_end_summary.normal_input_output_accuracy` and
`end_to_end_summary.strict_pass_rate` as engineering E2E functional metrics,
not FireAgent-Bench paper benchmark scores and not real-world emergency accuracy.

Non-authoritative example snapshot (not updated by normal runs):

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_results.example.json
```

Historical router-grounded ablation result:

```text
tests/evaluation/data/full_pipeline/full_pipeline_ablation_results.json
```

Generate it with:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

The ablation evaluator reuses the 300 SAFE-Router scenarios. The reported
`overall_accuracy` is a full-flow proxy; it is not a real-world emergency
response accuracy claim.
