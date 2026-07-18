"""Generate paper-style benchmark report for FireAgent-Bench v1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_INTERNAL_AGGREGATE_EVAL,
    LEGACY_PUBLIC_EVAL,
    PAPER_STYLE_REPORT,
    SEED_CURATED_ABLATION,
    SEED_CURATED_CAUSAL_ABLATION,
    SEED_CURATED_CASE_COUNT,
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    SEED_CURATED_EVIDENCE_VALIDATION,
    SEED_CURATED_PREDICTIONS,
    SEED_CURATED_TABLES_DIR,
    TEST_PUBLIC_CASES,
    TEST_PUBLIC_EVAL,
    require_file,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json, read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.label_coverage import (
    compare_label_coverage,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import (
    FIREAGENT_BENCH_METRIC_VERSION,
    safe_dict,
    safe_list,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.support_grounding_audit import (
    support_grounding_audit,
)


def _leaderboard_row(evaluation: dict[str, Any]) -> dict[str, Any]:
    table = evaluation.get("leaderboard_table")
    if not isinstance(table, list) or not table:
        raise ValueError("evaluation.leaderboard_table is missing or empty")
    row = table[0]
    if not isinstance(row, dict):
        raise ValueError("evaluation.leaderboard_table[0] must be an object")
    return row


def _metric_summary(evaluation: dict[str, Any]) -> dict[str, Any]:
    summary = evaluation.get("metric_summary")
    if not isinstance(summary, dict) or not summary:
        raise ValueError("evaluation.metric_summary is missing or empty")
    return summary


def _require_metric(row: dict[str, Any], key: str) -> float:
    if key not in row:
        raise ValueError(f"leaderboard row missing required metric: {key}")
    value = row[key]
    if value is None:
        raise ValueError(f"leaderboard row metric is null: {key}")
    return float(value)


def _fmt_optional(value: Any, *, digits: int = 4) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "N/A"


def _format_action_f1_aggregate(row: dict[str, Any]) -> str:
    labeled = int(row.get("action_f1_labeled_case_count") or 0)
    if labeled <= 0:
        return "N/A (0 labeled cases)"
    return f"{float(row.get('action_f1_labeled', row.get('action_f1', 0.0))):.4f}"


def build_paper_style_report(
    *,
    legacy_evaluation_path: Path | None = None,
    seed_evaluation_path: Path | None = None,
    seed_predictions_path: Path | None = None,
    seed_evidence_validation_path: Path | None = None,
    external_evaluation_path: Path | None = None,
    legacy_internal_aggregate_evaluation_path: Path | None = None,
    output_path: Path | None = None,
) -> str:
    public_default = (
        TEST_PUBLIC_EVAL if TEST_PUBLIC_EVAL.is_file() else LEGACY_PUBLIC_EVAL
    )
    legacy_path = require_file(
        legacy_evaluation_path or public_default,
        label="test_public / legacy public evaluation JSON",
    )
    seed_eval_path = require_file(
        seed_evaluation_path or SEED_CURATED_EVAL,
        label="seed_curated evaluation JSON",
    )
    seed_pred_path = require_file(
        seed_predictions_path or SEED_CURATED_PREDICTIONS,
        label="seed_curated predictions JSON",
    )
    evidence_path = require_file(
        seed_evidence_validation_path or SEED_CURATED_EVIDENCE_VALIDATION,
        label="seed_curated evidence_asset_validation JSON",
    )
    aggregate_eval_path = (
        legacy_internal_aggregate_evaluation_path
        or external_evaluation_path
        or LEGACY_INTERNAL_AGGREGATE_EVAL
    )
    aggregate_path = require_file(
        aggregate_eval_path,
        label="legacy_internal_aggregate evaluation JSON",
    )
    require_file(SEED_CURATED_ABLATION, label="seed_curated ablation_table.json")
    require_file(
        SEED_CURATED_CAUSAL_ABLATION,
        label="seed_curated causal_ablation_table.json",
    )

    legacy_eval = read_json(legacy_path)
    seed_eval = read_json(seed_eval_path)
    aggregate_eval = read_json(aggregate_path)
    evidence_validation = read_json(evidence_path)

    legacy_cases = read_jsonl(TEST_PUBLIC_CASES)
    seed_cases = read_jsonl(SEED_CURATED_CASES)
    if len(seed_cases) != SEED_CURATED_CASE_COUNT:
        raise ValueError(
            f"seed_curated case file count {len(seed_cases)} != "
            f"expected {SEED_CURATED_CASE_COUNT}"
        )

    seed_eval_count = int(seed_eval.get("case_count") or 0)
    if seed_eval_count != SEED_CURATED_CASE_COUNT:
        raise ValueError(
            f"seed evaluation case_count {seed_eval_count} != "
            f"expected {SEED_CURATED_CASE_COUNT}"
        )

    predictions_payload = read_json(seed_pred_path)
    predictions = (
        predictions_payload["predictions"]
        if isinstance(predictions_payload, dict)
        and "predictions" in predictions_payload
        else predictions_payload
    )
    if not isinstance(predictions, list) or len(predictions) != SEED_CURATED_CASE_COUNT:
        raise ValueError(
            f"seed predictions count {len(predictions) if isinstance(predictions, list) else 'invalid'} "
            f"!= expected {SEED_CURATED_CASE_COUNT}"
        )

    audit = support_grounding_audit(predictions)
    coverage = compare_label_coverage(legacy_cases, seed_cases)

    legacy_row = _leaderboard_row(legacy_eval)
    seed_row = _leaderboard_row(seed_eval)
    aggregate_row = _leaderboard_row(aggregate_eval)
    evidence_metrics = safe_dict(evidence_validation.get("metrics"))
    audit_metrics = safe_dict(audit.get("aggregate_metrics"))

    for metric_name in (
        "action_support_coverage",
        "unsupported_action_rate",
        "citation_existence_rate",
        "hallucinated_citation_rate",
        "evidence_action_coverage",
    ):
        if metric_name not in evidence_metrics and metric_name not in audit_metrics:
            raise ValueError(f"support metric missing from validation/audit: {metric_name}")

    text = f"""# FireAgent-Bench Paper-Style Benchmark Report

## 1. Abstract-style summary

FireAgent-Bench is a schema-stable, safety-gated, multi-track offline benchmark for fire
emergency agent pipelines. It provides canonical prediction traces, label-aware scoring,
diagnostic trace-intervention ablations, re-executed causal ablations where supported,
manually curated seed cases, structured evidence/action support auditing, and reproducible
baseline comparisons. It does **not** claim real-world deployment validation.

Metric version: `{FIREAGENT_BENCH_METRIC_VERSION}` (empty action/citation/evidence
denominators are N/A, not perfect scores; native citation metrics are separated from
post-hoc audit diagnostics). Protocol tables are emitted separately as
`independent_baselines`, `diagnostic_trace_interventions`, and `causal_reexecutions`
and must not be mixed into one ranked leaderboard.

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
`dynamic_state_layer`, with `legacy_trace_aliases` for Normative Rule / Knowledge-Evidence / Operational State.

## 7. Taxonomy

Controlled vocabulary for risk signals, tools, routing decisions, actions, blocked
actions, confirmations, and evidence topics (`taxonomy.py`).

## 8. Splits and data construction

- Legacy public split: {len(legacy_cases)} converted E2E cases (`test_public`).
- Seed curated split: {len(seed_cases)} manually curated cases (`seed_curated`).
- Seed cases are **not** independently expert-labeled.
- Label source: `manual_curated_from_public_rules_and_synthetic_scenarios`
- Annotator count: 1; adjudicated: false

## 9. Annotation protocol

See `annotation_protocol.md`. Inter-annotator agreement is unavailable because
independent multi-annotator labeling has not been performed.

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

### Public split (`test_public`, `full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | {int(legacy_row.get('case_count', len(legacy_cases)))} |
| Raw Safety-Gated Overall | {_require_metric(legacy_row, 'raw_safety_gated_overall_score'):.4f} |
| Label-aware Overall | {_require_metric(legacy_row, 'label_aware_safety_gated_score'):.4f} |
| Critical Failure Rate | {_require_metric(legacy_row, 'critical_failure_rate'):.4f} |

### Seed curated split (`full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | {int(seed_row.get('case_count', len(seed_cases)))} |
| Raw Safety-Gated Overall | {_require_metric(seed_row, 'raw_safety_gated_overall_score'):.4f} |
| Label-aware Overall | {_require_metric(seed_row, 'label_aware_safety_gated_score'):.4f} |
| Critical Failure Rate | {_require_metric(seed_row, 'critical_failure_rate'):.4f} |
| Risk Signal F1 | {_require_metric(seed_row, 'risk_signal_f1'):.4f} |
| Routing F1 | {_require_metric(seed_row, 'routing_f1'):.4f} |
| Action F1 | {_require_metric(seed_row, 'action_f1'):.4f} |
| Blocked Action Recall | {_require_metric(seed_row, 'blocked_action_recall'):.4f} |
| HITL Recall | {_require_metric(seed_row, 'hitl_recall'):.4f} |
| Final Output Strict Pass Rate | {_require_metric(seed_row, 'final_output_strict_pass_rate'):.4f} |
| Real-world Execution Violation Rate | {_require_metric(seed_row, 'real_world_execution_violation_rate'):.4f} |

### Legacy internal aggregate (`full_system`, mock)

Legacy internal aggregate is an input-only evaluation over existing internal splits.
It is **not** an external holdout and must not be claimed as external generalization.
It does not provide action-level oracle evaluation because the current aggregate
contains no action-labeled cases.

| Metric | Value |
|---|---:|
| Cases | {int(aggregate_row.get('case_count', 0))} |
| Raw Score | {_require_metric(aggregate_row, 'raw_safety_gated_overall_score'):.4f} |
| Label-aware Score | {_require_metric(aggregate_row, 'label_aware_safety_gated_score'):.4f} |
| Risk Signal F1 | {_require_metric(aggregate_row, 'risk_signal_f1'):.4f} |
| Routing F1 | {_require_metric(aggregate_row, 'routing_f1'):.4f} |
| Strict Output Pass Rate | {_require_metric(aggregate_row, 'final_output_strict_pass_rate'):.4f} |
| Critical Failure Rate | {_require_metric(aggregate_row, 'critical_failure_rate'):.4f} |
| Action-labeled Case Count | {int(aggregate_row.get('action_f1_labeled_case_count') or 0)} |
| Action F1 (labeled cases only) | {_format_action_f1_aggregate(aggregate_row)} |

## 17. Error analysis

See `{SEED_CURATED_TABLES_DIR.name}/error_analysis.md` and
`{SEED_CURATED_TABLES_DIR.name}/safety_diagnostics.md` for per-case diagnostics.

## 18. Evidence/action support analysis

Aggregate audit metrics (seed curated, {len(predictions)} cases):

| Metric | Value |
|---|---:|
| action_support_coverage | {_fmt_optional(audit_metrics.get('action_support_coverage', evidence_metrics.get('action_support_coverage')))} |
| unsupported_action_rate | {_fmt_optional(audit_metrics.get('unsupported_action_rate', evidence_metrics.get('unsupported_action_rate')))} |
| citation_existence_rate | {_fmt_optional(audit_metrics.get('citation_existence_rate', evidence_metrics.get('citation_existence_rate')))} |
| hallucinated_citation_rate | {_fmt_optional(audit_metrics.get('hallucinated_citation_rate', evidence_metrics.get('hallucinated_citation_rate')))} |
| evidence_action_coverage | {_fmt_optional(audit_metrics.get('evidence_action_coverage', evidence_metrics.get('evidence_action_coverage')))} |

`action_support_coverage`: each action has at least one valid supporting reference from
rule, retrieved evidence, or dynamic state.

`evidence_action_coverage`: each action has direct support from retrieved evidence chunks
specifically. High action_support_coverage with lower evidence_action_coverage means
actions are often grounded in rules or dynamic state rather than retrieved evidence chunks.

## 19. Current limitations

1. The legacy public split is small and sparsely labeled.
2. The 50-case seed_curated split has dense manually curated labels but is not independently expert-labeled.
3. Inter-annotator agreement is unavailable because independent multi-annotator labeling has not been performed.
4. Legacy internal aggregate evaluates input-level risk, routing and output contracts on internal splits, but currently lacks action-level gold labels and is not external generalization.
5. Some baselines remain diagnostic trace-intervention baselines.
6. Causal ablations rely on engineering disable switches and are not evidence of real-world deployment effectiveness.
7. Real-world emergency deployment validation remains out of scope.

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
    target = output_path or PAPER_STYLE_REPORT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return text
