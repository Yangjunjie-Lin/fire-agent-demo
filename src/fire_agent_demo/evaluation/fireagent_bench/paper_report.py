"""Generate paper-style benchmark report for FireAgent-Bench v1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .io import read_json, read_jsonl
from .label_coverage import compare_label_coverage
from .metrics import safe_dict, safe_list
from .support_grounding_audit import support_grounding_audit


REPO_ROOT = Path(__file__).resolve().parents[4]


def build_paper_style_report(
    *,
    legacy_evaluation_path: Path | None = None,
    seed_evaluation_path: Path | None = None,
    seed_predictions_path: Path | None = None,
    output_path: Path | None = None,
) -> str:
    legacy_eval = read_json(
        legacy_evaluation_path
        or REPO_ROOT
        / "tests/evaluation/fireagent_bench/results/full_system_mock.json"
    )
    seed_eval = {}
    if seed_evaluation_path and seed_evaluation_path.exists():
        seed_eval = read_json(seed_evaluation_path)
    legacy_cases = read_jsonl(
        REPO_ROOT / "tests/evaluation/fireagent_bench/cases/fireagent_bench_test_public.jsonl"
    )
    seed_cases = read_jsonl(
        REPO_ROOT / "tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl"
    )
    coverage = compare_label_coverage(legacy_cases, seed_cases)
    audit = {}
    if seed_predictions_path and seed_predictions_path.exists():
        payload = read_json(seed_predictions_path)
        predictions = (
            payload["predictions"]
            if isinstance(payload, dict) and "predictions" in payload
            else payload
        )
        audit = support_grounding_audit(predictions)
    legacy_summary = safe_dict(legacy_eval.get("metric_summary"))
    seed_summary = safe_dict(seed_eval.get("metric_summary"))
    text = f"""# FireAgent-Bench Paper-Style Benchmark Report

## 1. Abstract-style summary

FireAgent-Bench is a schema-stable, safety-gated, multi-track offline benchmark for fire
emergency agent pipelines. It provides canonical prediction traces, label-aware scoring,
diagnostic trace-intervention ablations, re-executed causal ablations where supported,
manually curated seed cases, structured evidence/action support auditing, and reproducible
baseline comparisons. It does **not** claim real-world deployment validation.

## 2. Benchmark motivation

Prior evaluations used incompatible schemas and mixed routing, scenario-matrix, and
functional checks. FireAgent-Bench unifies these into one offline protocol with explicit
safety gates and controlled vocabulary.

## 3. Task definition

Given an emergency scenario (optionally with dynamic snapshots), systems must produce a
normalized prediction trace covering risk understanding, routing, evidence grounding,
actions, safety blocking, HITL, and final briefing under fail-closed constraints.

## 4. System/pipeline interface

Systems run through `run_full_pipeline()` and export traces via `prediction_export.py`.
`real_world_execution_allowed` must remain false in all benchmark artifacts.

## 5. Case schema

Cases include input, optional dynamic snapshots, dense gold labels (seed curated), and
annotation metadata. Splits: `test_public` (legacy-converted), `seed_curated`
(manually curated), `dev`, `challenge`.

## 6. Prediction trace schema

Engineering module names: `rule_evidence_layer`, `knowledge_evidence_layer`,
`dynamic_state_layer`, with `legacy_trace_aliases` for 4A/4B/4C.

## 7. Taxonomy

Controlled vocabulary for risk signals, tools, routing decisions, actions, blocked
actions, confirmations, and evidence topics (`taxonomy.py`).

## 8. Splits and data construction

- Legacy public split: 12 converted E2E cases (`test_public`).
- Seed curated split: {len(seed_cases)} manually curated cases (`seed_curated`).
- Seed cases are **not** independently expert-labeled.

## 9. Annotation protocol

See `annotation_protocol.md`. Inter-annotator agreement is not reported for the current
curated seed set because it has not yet undergone independent multi-annotator labeling.

## 10. Metrics

Risk, routing, evidence, action, safety, HITL, final briefing, robustness, efficiency.

## 11. Safety-gated scoring

Critical failures zero the case score. Critical Failure Rate is reported separately.

## 12. Label-aware scoring

Reweighted over applicable metric groups only; important for sparse legacy labels.

## 13. Baselines

Some baselines are independently re-executed (`legacy_query_router`), while others remain
diagnostic trace-intervention baselines. Reports separate protocols via `baseline_protocol`.

## 14. Diagnostic trace-intervention ablation

Legacy `no_4a` / `no_4b` / `no_4c` methods edit completed traces. `causal_claim: false`.

## 15. Re-executed causal ablation

`causal_no_*` methods re-run the pipeline with `disabled_modules`. Unsupported modules
must report `method_status = not_supported_by_current_pipeline`.

## 16. Results

### Legacy public split (`full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | {legacy_summary.get('case_count', 12)} |
| Raw Safety-Gated Overall | {legacy_summary.get('raw_safety_gated_overall_score', 0.0):.4f} |
| Label-aware Overall | {legacy_summary.get('label_aware_safety_gated_score', 0.0):.4f} |
| Critical Failure Rate | {legacy_summary.get('critical_failure_rate', 0.0):.4f} |

### Seed curated split (`full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | {seed_summary.get('case_count', len(seed_cases))} |
| Raw Safety-Gated Overall | {seed_summary.get('raw_safety_gated_overall_score', 0.0):.4f} |
| Label-aware Overall | {seed_summary.get('label_aware_safety_gated_score', 0.0):.4f} |
| Critical Failure Rate | {seed_summary.get('critical_failure_rate', 0.0):.4f} |

## 17. Error analysis

See `error_analysis.md` and `safety_diagnostics.md` for per-case critical failures.

## 18. Evidence/action support analysis

Aggregate audit metrics (seed curated when available):

| Metric | Value |
|---|---:|
| action_support_coverage | {safe_dict(audit.get('aggregate_metrics')).get('action_support_coverage', 0.0):.4f} |
| citation_existence_rate | {safe_dict(audit.get('aggregate_metrics')).get('citation_existence_rate', 0.0):.4f} |
| evidence_action_coverage | {safe_dict(audit.get('aggregate_metrics')).get('evidence_action_coverage', 0.0):.4f} |

## 19. Limitations

1. Current public split is small and legacy-converted.
2. Curated seed set is not equivalent to independently expert-labeled benchmark.
3. Offline evaluation does not validate real-world emergency deployment.
4. Causal ablation is only reported for modules with pipeline disable switches.
5. Action support coverage and citation exposure may remain limited.

## 20. Future work

- Independent expert labeling and adjudication with IAA reporting.
- Expanded seed curated and private challenge splits.
- Upstream Composer citation adapter after human review.
- Full causal ablation for modules not yet exposing clean disable switches.

## Label coverage comparison

Legacy public risk_signals coverage: {coverage['legacy_public']['field_coverage'].get('risk_signals', 0.0):.2f}

Seed curated risk_signals coverage: {coverage['seed_curated']['field_coverage'].get('risk_signals', 0.0):.2f}

Seed curated required_actions coverage: {coverage['seed_curated']['field_coverage'].get('required_actions', 0.0):.2f}
"""
    target = (
        output_path
        or REPO_ROOT
        / "tests/evaluation/fireagent_bench/reports/fireagent_bench_paper_style_report.md"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return text
