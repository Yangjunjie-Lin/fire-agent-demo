# Full-pipeline evaluation

```bash
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py \
  --agent-brain-mode llm_mock \
  --no-write

python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py \
  --agent-brain-mode llm_mock \
  --no-write
```

The primary arms are Deterministic Agent Brain and Constrained LLM Agent Brain. The mock arm changes catalog action selection, priority, and evidence binding through the same strict validator/merger used by API mode. Reports include action-level metrics, safety retention, fallback, final/HITL correctness, boundary audit, resource usage, and case-level diffs.

## Reproduction provenance contract

Exact-reproduction provenance uses `git_status_entry_count`; the compatibility
field `dirty_path_count` must equal the number of non-empty porcelain status
entries. `git_visible_repository_state` covers only a stable HEAD and the
Git-visible worktree captured at run start. It excludes ignored files,
environment variables, databases, caches, the operating system, hardware, and
other external state.

The case-path entry binds one immutable byte snapshot as
`single_read_case_bundle`. Caller-provided cases are instead labeled
`caller_supplied_preloaded_cases` and cannot claim byte binding. Both paths
validate the complete Oracle/oracle contract, normcase-normalized uniqueness,
ancestor and Windows path safety, and duplicate `case_id` rules before
truncation or pipeline execution.
