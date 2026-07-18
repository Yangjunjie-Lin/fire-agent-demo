"""Single source of truth for benchmark evaluation artifacts."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import first_not_none, format_metric
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_INTERNAL_AGGREGATE_EVAL,
    LEGACY_PUBLIC_EVAL,
    OUTPUTS_ROOT,
    PAPER_MANIFESTS_DIR,
    PAPER_REPORTS_DIR,
    REPO_ROOT,
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    SEED_CURATED_PREDICTIONS,
    TEST_PUBLIC_CASES,
    TEST_PUBLIC_EVAL,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import (
    FIREAGENT_BENCH_METRIC_VERSION,
)


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def git_dirty() -> bool:
    try:
        return bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=REPO_ROOT, text=True
            ).strip()
        )
    except Exception:
        return True


def git_branch() -> str:
    try:
        return subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def load_evaluation_summary(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"missing": True, "path": str(path)}
    payload = json.loads(path.read_text(encoding="utf-8"))
    summary = payload.get("metric_summary") or {}
    row = (payload.get("leaderboard_table") or [{}])[0]
    return {
        "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "sha256": sha256_file(path),
        "method": payload.get("method"),
        "case_count": payload.get("case_count") or summary.get("case_count"),
        "metric_version": payload.get(
            "fireagent_bench_metric_version", FIREAGENT_BENCH_METRIC_VERSION
        ),
        "raw_score": first_not_none(
            summary.get("raw_safety_gated_overall_score"),
            summary.get("safety_gated_overall_score"),
        ),
        "label_aware_score": summary.get("label_aware_safety_gated_score"),
        "critical_failure_rate": summary.get("critical_failure_rate"),
        "strict_output_pass_rate": first_not_none(
            summary.get("strict_output_pass_rate"),
            row.get("final_output_strict_pass_rate"),
        ),
        "routing_f1": first_not_none(
            summary.get("routing_decision_f1"), summary.get("scenario_tool_f1")
        ),
        "evidence_score": first_not_none(
            summary.get("evidence_support_rate"), summary.get("citation_support_rate")
        ),
        "blocked_action_recall": summary.get("blocked_action_recall"),
        "hitl_recall": summary.get("hitl_recall"),
        "provider_llm_call_count": summary.get("provider_llm_call_count"),
        "mock_llm_call_count": summary.get("mock_llm_call_count"),
        "llm_call_count": summary.get("llm_call_count"),
        "agent_brain_mode": payload.get("agent_brain_mode"),
        "protocol": payload.get("execution_protocol") or payload.get("baseline_protocol"),
        "stale": False,
        "reference_prediction_sha": payload.get("reference_prediction_sha"),
        "reference_evaluation_sha": payload.get("reference_evaluation_sha"),
    }


def build_result_registry() -> dict[str, Any]:
    public_eval = TEST_PUBLIC_EVAL if TEST_PUBLIC_EVAL.is_file() else LEGACY_PUBLIC_EVAL
    entries = [
        {
            "split": "seed_curated",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "agent_brain_mode": "llm_mock",
            "formal_eligible": False,
            "cases": str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
            "cases_sha256": sha256_file(SEED_CURATED_CASES),
            "predictions": str(SEED_CURATED_PREDICTIONS.relative_to(REPO_ROOT)).replace(
                "\\", "/"
            ),
            "predictions_sha256": sha256_file(SEED_CURATED_PREDICTIONS),
            "result": load_evaluation_summary(SEED_CURATED_EVAL),
            "generation_command": (
                "python scripts/evaluation/fireagent_bench/compare_methods.py "
                "--cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl "
                "--agent-brain-mode llm_mock --output-dir outputs/fireagent_bench_v1/seed_curated "
                "--reports-dir artifacts/fireagent_bench_v1/paper/tables/seed_curated "
                "--save-predictions"
            ),
        },
        {
            "split": "test_public",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "agent_brain_mode": "llm_mock",
            "formal_eligible": False,
            "cases": str(TEST_PUBLIC_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
            "cases_sha256": sha256_file(TEST_PUBLIC_CASES),
            "predictions": "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json",
            "predictions_sha256": sha256_file(
                OUTPUTS_ROOT / "test_public/full_system_mock_predictions.json"
            ),
            "result": load_evaluation_summary(public_eval),
            "generation_command": (
                "python scripts/evaluation/fireagent_bench/run_fireagent_bench.py "
                "--cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl "
                "--method full_system --agent-brain-mode llm_mock "
                "--output outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json"
            ),
        },
        {
            "split": "legacy_internal_aggregate",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "agent_brain_mode": "llm_mock",
            "formal_eligible": False,
            "result": load_evaluation_summary(LEGACY_INTERNAL_AGGREGATE_EVAL),
            "stale": not LEGACY_INTERNAL_AGGREGATE_EVAL.is_file(),
            "generation_command": (
                "python scripts/evaluation/fireagent_bench/run_legacy_internal_aggregate.py"
            ),
        },
    ]
    return {
        "schema": "fireagent_bench_result_registry_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": git_head(),
        "git_dirty": git_dirty(),
        "branch": git_branch(),
        "metric_version": FIREAGENT_BENCH_METRIC_VERSION,
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "entries": entries,
        "reference_full_system": {
            "split": "seed_curated",
            "method": "full_system",
            "evaluation_sha256": sha256_file(SEED_CURATED_EVAL),
            "predictions_sha256": sha256_file(SEED_CURATED_PREDICTIONS),
        },
    }


def write_result_registry(
    path: Path | None = None,
    *,
    mirror_path: Path | None = None,
) -> Path:
    from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
        remap_under_root,
        resolve_artifact_root,
        resolve_output_root,
    )

    output_root = resolve_output_root()
    artifact_root = resolve_artifact_root()
    registry = build_result_registry()
    out = path or OUTPUTS_ROOT / "result_registry.json"
    out = remap_under_root(
        out,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    mirror = mirror_path or (PAPER_MANIFESTS_DIR / "experiment_results.json")
    mirror = remap_under_root(
        mirror,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    mirror.parent.mkdir(parents=True, exist_ok=True)
    mirror.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def entry_by_split(registry: dict[str, Any], split: str) -> dict[str, Any] | None:
    for entry in registry.get("entries", []):
        if entry.get("split") == split:
            return entry
    return None


def render_summary_markdown(registry: dict[str, Any]) -> str:
    seed = entry_by_split(registry, "seed_curated")
    public = entry_by_split(registry, "test_public")
    aggregate = entry_by_split(registry, "legacy_internal_aggregate")
    seed_r = (seed or {}).get("result") or {}
    public_r = (public or {}).get("result") or {}
    agg_r = (aggregate or {}).get("result") or {}
    block = f"""## Reproducible mock runs (machine-generated)

Canonical numbers come from `outputs/fireagent_bench_v1/result_registry.json`.
Do not hand-edit these tables. Mock runs are **not** formal paper results.

### test_public (full_system mock)

| Cases | Raw | Label-Aware | CFR | Routing F1 | Evidence | Blocked Recall | HITL Recall | Final Strict |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| {public_r.get('case_count', 'N/A')} | {format_metric(public_r.get('raw_score'))} | {format_metric(public_r.get('label_aware_score'))} | {format_metric(public_r.get('critical_failure_rate'))} | {format_metric(public_r.get('routing_f1'))} | {format_metric(public_r.get('evidence_score'))} | {format_metric(public_r.get('blocked_action_recall'))} | {format_metric(public_r.get('hitl_recall'))} | {format_metric(public_r.get('strict_output_pass_rate'))} |

### seed_curated (full_system mock)

| Cases | Raw | Label-Aware | CFR | Final Strict | Provider LLM Calls |
|---:|---:|---:|---:|---:|---:|
| {seed_r.get('case_count', 'N/A')} | {format_metric(seed_r.get('raw_score'))} | {format_metric(seed_r.get('label_aware_score'))} | {format_metric(seed_r.get('critical_failure_rate'))} | {format_metric(seed_r.get('strict_output_pass_rate'))} | {format_metric(seed_r.get('provider_llm_call_count'), digits=1)} |

### legacy_internal_aggregate

| Status | Raw | Note |
|---|---:|---|
| {"STALE" if agg_r.get("missing") or aggregate.get("stale") else "current"} | {format_metric(agg_r.get('raw_score'))} | Internal aggregate only; not external generalization. |
"""
    return block


def update_summary_file(
    registry: dict[str, Any],
    *,
    summary_path: Path | None = None,
) -> None:
    from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
        remap_under_root,
        resolve_artifact_root,
        resolve_output_root,
    )

    path = summary_path or (PAPER_REPORTS_DIR / "fireagent_bench_summary.md")
    if summary_path is None:
        path = remap_under_root(
            path,
            kind="artifact",
            output_root=resolve_output_root(),
            artifact_root=resolve_artifact_root(),
            repo_root=REPO_ROOT,
        )
    if not path.is_file():
        return
    block = render_summary_markdown(registry)
    text = path.read_text(encoding="utf-8")
    marker = "## Reproducible mock runs (machine-generated)"
    alt = "## Reproducible public mock run"
    if marker in text:
        prefix = text.split(marker, 1)[0]
    elif alt in text:
        prefix = text.split(alt, 1)[0]
    else:
        prefix = text.rstrip() + "\n\n"
    path.write_text(prefix + block, encoding="utf-8")


def validate_head_binding(
    *,
    registry: dict[str, Any],
    paper_manifest: dict[str, Any] | None = None,
    runner_manifest: dict[str, Any] | None = None,
    evaluator_manifest: dict[str, Any] | None = None,
    test_status_head: str | None = None,
) -> list[str]:
    head = git_head()
    errors: list[str] = []
    if registry.get("commit_sha") != head:
        errors.append(f"registry commit_sha {registry.get('commit_sha')} != HEAD {head}")
    if paper_manifest and paper_manifest.get("commit_sha") != head:
        errors.append(
            f"paper_manifest commit_sha {paper_manifest.get('commit_sha')} != HEAD {head}"
        )
    if test_status_head and test_status_head != head:
        errors.append(f"test_status HEAD {test_status_head} != HEAD {head}")
    if runner_manifest and runner_manifest.get("source_commit_sha") != head:
        errors.append("runner manifest source_commit_sha mismatch")
    if evaluator_manifest and evaluator_manifest.get("source_commit_sha") != head:
        errors.append("evaluator manifest source_commit_sha mismatch")
    return errors


def attach_causal_reference(
    evaluation: dict[str, Any],
    *,
    reference_eval_path: Path,
    reference_pred_path: Path | None = None,
    split: str = "seed_curated",
) -> dict[str, Any]:
    ref_eval_sha = sha256_file(reference_eval_path)
    current_ref = evaluation.get("reference_evaluation_sha")
    stale = current_ref is not None and current_ref != ref_eval_sha
    evaluation["reference_method"] = "full_system"
    evaluation["reference_split"] = split
    evaluation["reference_evaluation_sha"] = ref_eval_sha
    try:
        rel_eval = reference_eval_path.relative_to(REPO_ROOT)
    except ValueError:
        rel_eval = reference_eval_path
    evaluation["reference_evaluation_path"] = str(rel_eval).replace("\\", "/")
    if reference_pred_path and reference_pred_path.is_file():
        evaluation["reference_prediction_sha"] = sha256_file(reference_pred_path)
        try:
            rel_pred = reference_pred_path.relative_to(REPO_ROOT)
        except ValueError:
            rel_pred = reference_pred_path
        evaluation["reference_prediction_path"] = str(rel_pred).replace("\\", "/")
    evaluation["reference_status"] = "stale_reference" if stale else "valid"
    evaluation["source_commit_sha"] = git_head()
    return evaluation
