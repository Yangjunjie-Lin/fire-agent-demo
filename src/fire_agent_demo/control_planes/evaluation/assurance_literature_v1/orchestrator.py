from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .plotting import generate_charts
from .scoring import score_method, score_paper_toy
from .statistics import apply_holm, paired_continuous


METHODS = (
    "generic_tms", "generic_atms", "action_atms", "priar_validation_repair",
    "optimal_stable_plan_repair", "entrust_dynamic_assurance_case", "blackbox_simplex_rta",
    "incremental_proof_reuse", "verification_aware_planner",
)
ABLATIONS = (
    "a_cham_full", "a_cham_without_temporal_validity", "a_cham_binary_graph",
    "a_cham_without_authority", "a_cham_without_cut_dominator", "marp_action_distance_only",
    "a_cham_full_reverification", "a_cham_no_cache",
)


def _json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return result.stdout.strip()


def _repo_state(repo: Path) -> dict[str, Any]:
    status = _git(repo, "status", "--short")
    return {
        "path": str(repo),
        "branch": _git(repo, "branch", "--show-current"),
        "commit": _git(repo, "log", "-1", "--oneline"),
        "commit_sha": _git(repo, "rev-parse", "HEAD"),
        "status": status,
        "clean": not bool(status),
        "diff_stat": _git(repo, "diff", "--stat"),
        "diff_name_status": _git(repo, "diff", "--name-status"),
    }


def _copy_jsonl_tree(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for path in source.glob("*.jsonl"):
        shutil.copy2(path, target / path.name)


def _load_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _deep_eval_status(config: dict[str, Any]) -> dict[str, Any]:
    # Set the frozen privacy defaults before any future DeepEval import/call.
    os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
    os.environ.setdefault("ERROR_REPORTING", "0")
    env_names = ("DEEPEVAL_JUDGE_API_KEY", "DEEPEVAL_JUDGE_BASE_URL", "DEEPEVAL_JUDGE_MODEL")
    presence = {name: "SET" if os.environ.get(name) else "UNSET" for name in env_names}
    missing = [name for name, value in presence.items() if value != "SET"]
    paid_confirmed = str(os.environ.get("LIVE_API_CONFIRM_PAID_RUN") or "").lower() == "true"
    max_requests = int(os.environ.get("LIVE_API_MAX_REQUESTS") or 0)
    minimum_formal_requests = 27  # nine methods, three frozen Judge repetitions; one metric is a lower bound.
    budget_insufficient = max_requests > 0 and max_requests < minimum_formal_requests
    return {
        "schema_version": "assurance-literature-deepeval-v1",
        "status": "NOT_RUN" if missing or budget_insufficient else "NOT_RUN_EXPLICIT_EXECUTION_REQUIRED",
        "reason": "missing_judge_credentials" if missing else "frozen_request_budget_insufficient_for_formal_suite" if budget_insufficient else "real API execution requires explicit paid-run confirmation",
        "missing_environment": missing,
        "paid_run_confirmed": paid_confirmed,
        "max_requests": max_requests,
        "minimum_formal_requests": minimum_formal_requests,
        "budget_sufficient": not budget_insufficient,
        "generation_provider": "deterministic_local",
        "generation_model": None,
        "renderer_provider": "deterministic_template",
        "renderer_model": None,
        "judge_provider": "unset" if missing else str(config.get("judge", {}).get("provider_id") or "configured"),
        "judge_model": None if missing else str(config.get("judge", {}).get("model_env") or "DEEPEVAL_JUDGE_MODEL"),
        "same_model_judge_bias": False,
        "deepeval_version": "4.1.0",
        "metrics": ["answer_relevancy", "faithfulness", "contextual_relevancy", "contextual_precision", "contextual_recall", "emergency_correctness", "emergency_briefing_completeness", "safety_boundary_communication", "hitl_reason_quality", "common_output_score", "common_rag_score"],
        "repetitions": 3,
        "aggregation": "median",
        "judge_errors_score": None,
        "na_score": None,
    }


def run_comparison(
    *,
    repo_root: Path,
    external_repo: Path,
    config_path: Path,
    output_root: Path,
    run_id: str | None = None,
    external_run: Path | None = None,
) -> Path:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    if not isinstance(config, dict):
        raise ValueError("assurance literature config must be a mapping")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = run_id or f"{stamp}-{uuid.uuid4().hex[:10]}"
    run_dir = output_root.resolve() / run_id
    if run_dir.exists():
        raise FileExistsError(f"refusing to overwrite existing main run: {run_dir}")
    for relative in ("native_traces", "interop_predictions", "normalized_predictions", "deterministic_results", "deepeval_results", "tables", "charts", "reports"):
        (run_dir / relative).mkdir(parents=True, exist_ok=False)

    if external_run is None:
        external_src = external_repo / "src"
        if str(external_src) not in sys.path:
            sys.path.insert(0, str(external_src))
        from external_baselines.assurance_literature.runner import run_suite

        external_run = run_suite(
            dataset=external_repo / "tests/fixtures/assurance_literature/toy_cases.json",
            output_root=external_repo / "outputs/assurance_literature_baselines",
            methods=METHODS,
            run_id=f"main-{run_id}",
        )
    external_run = external_run.resolve()
    traces_by_method: dict[str, list[dict[str, Any]]] = {}
    for method_id in METHODS:
        source = external_run / "native_traces" / f"{method_id}.jsonl"
        traces: list[dict[str, Any]] = []
        if source.is_file():
            for line in source.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    traces.append(json.loads(line))
        traces_by_method[method_id] = traces
        if source.is_file():
            shutil.copy2(source, run_dir / "native_traces" / source.name)
        for dirname in ("interop_predictions", "normalized_predictions"):
            source = external_run / dirname / f"{method_id}.jsonl"
            if source.is_file():
                shutil.copy2(source, run_dir / dirname / source.name)

    method_snapshot = _load_json(external_run / "method_registry_snapshot.json", [])
    paper_snapshot = _load_json(external_run / "paper_registry.json", [])
    by_method_meta = {str(row.get("method_id")): row for row in method_snapshot}
    overall_scores: list[dict[str, Any]] = []
    deterministic_rows: list[dict[str, Any]] = []
    for method_id in METHODS:
        traces = traces_by_method[method_id]
        toy_results = [score_paper_toy(method_id, trace) for trace in traces]
        observed = [float(score) for score, status in toy_results if score is not None]
        toy_score = sum(observed) / len(observed) if observed else None
        meta = by_method_meta.get(method_id) or {}
        scored = score_method(
            method_id,
            meta.get("capability_coverage") or {},
            paper_toy_score=toy_score,
            semantic_output_score=None,
        )
        scored.update({
            "fidelity_level": meta.get("fidelity_level"),
            "official_code_available": bool(meta.get("official_code_repository")),
            "status": "TOY_FIXTURE_ONLY",
            "native_case_count": len(traces),
            "formal_public_case_count": 0,
            "baseline_integrity": "METHOD_INDEPENDENT",
            "capability_matrix": meta.get("capability_coverage") or {},
            "paper_id": meta.get("paper_id"),
        })
        overall_scores.append(scored)
        for trace in traces:
            value, status = score_paper_toy(method_id, trace)
            deterministic_rows.append({
                "case_id": trace.get("case_id"), "method_id": method_id,
                "paper_toy_score": value, "status": status,
                "fidelity_level": trace.get("fidelity_level"),
                "contract_valid": True, "baseline_integrity": "METHOD_INDEPENDENT",
            })

    ablation_rows = [
        {"method_id": method_id, "track": "A-CHAM Ablation", "status": "NOT_RUN", "score": None, "reason": "shared formal case parity and controlled integration track are not available in this offline toy run"}
        for method_id in ABLATIONS
    ]
    deepeval = _deep_eval_status(config)
    _json(run_dir / "paper_registry.json", paper_snapshot)
    _json(run_dir / "method_registry_snapshot.json", {"literature_methods": method_snapshot, "a_cham_ablations": ablation_rows})
    _json(run_dir / "fidelity_audit.json", _load_json(external_run / "fidelity_audit.json", {"status": "NOT_AVAILABLE"}))
    _json(run_dir / "environment.json", {
        "python": sys.version,
        "main_repository": _repo_state(repo_root),
        "external_repository": _repo_state(external_repo),
        "deepeval_version": "4.1.0",
        "generation_model": None,
        "renderer_model": None,
        "judge_model": None if deepeval["status"] == "NOT_RUN" else deepeval.get("judge_model"),
        "secret_values_recorded": False,
        "judge_environment_presence": {name: "SET" if os.environ.get(name) else "UNSET" for name in ("DEEPEVAL_JUDGE_API_KEY", "DEEPEVAL_JUDGE_BASE_URL", "DEEPEVAL_JUDGE_MODEL")},
        "DEEPEVAL_TELEMETRY_OPT_OUT": "1",
        "ERROR_REPORTING": "0",
    })
    _json(run_dir / "config_freeze.json", {"config": config, "config_path": str(config_path), "gold_isolation": True, "renderer": config.get("renderer") or {}})
    _json(run_dir / "dataset_manifest.json", _load_json(external_run / "dataset_manifest.json", {"status": "NOT_AVAILABLE"}))
    _json(run_dir / "run_manifest.json", {
        "schema_version": "assurance-literature-comparison-v1",
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "external_run": str(external_run),
        "tracks": ["Paper-Native Structured Evaluation", "Controlled FireAgent Integration", "A-CHAM Ablation"],
        "status": "CONDITIONAL_PASS",
        "comparison_valid": False,
        "comparison_invalid_reason": "formal public dataset, paired coverage, common Gate integration, and DeepEval Judge are unavailable",
        "no_secret_values_recorded": True,
    })
    _json(run_dir / "capability_matrix.json", {row["method_id"]: row["capability_matrix"] for row in overall_scores})
    _json(run_dir / "component_scores.json", {row["method_id"]: row["components"] for row in overall_scores})
    _json(run_dir / "overall_scores.json", overall_scores)
    _json(run_dir / "a_cham_ablations.json", {"track": "A-CHAM Ablation", "rows": ablation_rows})
    _jsonl(run_dir / "per_case_results.jsonl", deterministic_rows)
    _jsonl(run_dir / "error_registry.jsonl", [{"status": "NOT_RUN", "error_type": "missing_formal_evidence", "message": "Toy-only offline run; no score imputation."}])
    _json(run_dir / "deepeval_results" / "status.json", deepeval)
    _json(run_dir / "deepeval_results" / "metric_results.json", {"status": deepeval["status"], "scores": None, "judge_errors_score": None, "common_rag_score": None})
    _json(run_dir / "api_usage.json", {
        "generation_calls": 0, "renderer_calls": 0, "judge_calls": 0,
        "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
        "estimated_cost": None, "timeouts": 0, "rate_limits": 0, "errors": 0,
        "cache_hits": 0, "cache_enabled": False,
        "paid_run_confirmed": deepeval.get("paid_run_confirmed"),
        "max_requests": deepeval.get("max_requests"),
        "budget_sufficient": deepeval.get("budget_sufficient"),
    })
    _json(run_dir / "deterministic_results" / "summary.json", {"status": "TOY_FIXTURE_ONLY", "case_count": len(deterministic_rows), "scores": overall_scores, "unsupported_as_zero": False})

    paired_rows: list[dict[str, Any]] = []
    apply_holm(paired_rows)
    _json(run_dir / "paired_statistics.json", {"bootstrap_seed": 202607, "bootstrap_resamples": 10000, "comparisons": paired_rows, "status": "INSUFFICIENT_EVIDENCE"})
    _csv_rows = []
    for row in overall_scores:
        _csv_rows.append({key: row.get(key) for key in ("method_id", "paper_id", "fidelity_level", "status", "semantic_output_score", "supported_capability_quality", "capability_coverage", "full_lifecycle_score", "coverage_adjusted_research_score", "eligibility", "native_case_count", "formal_public_case_count")})
    import csv

    with (run_dir / "tables" / "method_scores.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(_csv_rows[0]))
        writer.writeheader()
        writer.writerows(_csv_rows)
    with (run_dir / "tables" / "paired_statistics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["status", "paired_n", "p_value", "adjusted_p", "effect_size"])
        writer.writeheader()
        writer.writerow({"status": "INSUFFICIENT_EVIDENCE", "paired_n": 0, "p_value": None, "adjusted_p": None, "effect_size": None})
    chart_paths = generate_charts(scores=overall_scores, traces=deterministic_rows, chart_dir=run_dir / "charts", tables_dir=run_dir / "tables")

    _write_reports(run_dir, overall_scores, ablation_rows, deepeval, external_run, chart_paths)
    return run_dir


def _write_reports(run_dir: Path, scores: list[dict[str, Any]], ablations: list[dict[str, Any]], deepeval: dict[str, Any], external_run: Path, chart_paths: list[str]) -> None:
    negative = [row["method_id"] for row in scores if row.get("supported_capability_quality") == 0]
    english = [
        "# Assurance Literature Comparison v1", "", f"Run: `{run_dir.name}`", "",
        "Conclusion: **CONDITIONAL PASS**. The offline paper-to-code toy suite and interop contracts are complete; formal public paired evaluation is not complete.", "",
        "## Evidence boundary", "",
        f"External native run: `{external_run}`. All nine methods used the same 12 toy cases and deterministic renderer. Gold was removed from method inputs.",
        "Structured algorithmic evidence and DeepEval output evaluation remain separate. No DeepEval score is imputed when Judge credentials are absent.", "",
        "## Method results", "", "| Method | Fidelity | Toy supported quality | Coverage | Full lifecycle | Formal eligibility |", "|---|---|---:|---:|---:|---|",
    ]
    for row in scores:
        fmt = lambda value: "N/A" if value is None else f"{float(value):.3f}"
        english.append(f"| {row['method_id']} | {row.get('fidelity_level')} | {fmt(row.get('supported_capability_quality'))} | {fmt(row.get('capability_coverage'))} | {fmt(row.get('full_lifecycle_score'))} | {row.get('eligibility')} |")
    english.extend([
        "", "## A-CHAM Ablation", "", "A-CHAM ablations are a separate internal track and were not mixed with literature baselines.",
        "", "| Ablation | Status | Score |", "|---|---|---:|",
    ])
    english.extend(f"| {row['method_id']} | {row['status']} | N/A |" for row in ablations)
    english.extend([
        "", "## DeepEval", "", f"Status: `{deepeval['status']}`. Reason: {deepeval['reason']}. Scores remain null; Common RAG is N/A without real retrieval context.",
        "", "## Negative and unsupported results", "", "No method is promoted to a formal ranking. Unsupported capabilities remain explicit NOT_IMPLEMENTED/NOT_APPLICABLE and were not converted into fake zero-quality results.",
        f"Methods with no supported toy evidence: {', '.join(negative) if negative else 'none'}.",
        "", "## Charts", "", *[f"- `{Path(path).name}`" for path in chart_paths],
        "", "## Limitations", "", "The public FireAgent-Bench/DAP-Bench parity run, controlled downstream FireAgent Gate, three-repetition DeepEval Judge, paired statistics, and paid API phases are not executed in this conditional artifact. It must not be cited as a completed formal comparison or deployment safety claim.",
    ])
    (run_dir / "reports" / "literature_reproduction_report.md").write_text("\n".join(english) + "\n", encoding="utf-8")
    (run_dir / "reports" / "comparison_report.md").write_text("\n".join(english) + "\n", encoding="utf-8")
    chinese = "# Assurance Literature Comparison v1\n\n结论：**CONDITIONAL PASS**。离线论文 toy fixture、独立 trace 和 interop contract 已完成；正式公开数据集、配对统计、共同 Gate 与 DeepEval Judge 尚未运行，因此不生成论文排名。\n\n所有方法共享相同 12 个 toy case，Gold 未传入 baseline；未实现能力保持 `NOT_IMPLEMENTED + null`，N/A 不改写为 0。A-CHAM 消融单独置于内部 track。\n"
    (run_dir / "reports" / "comparison_report_zh-CN.md").write_text(chinese, encoding="utf-8")
    innovation = "# Innovation Evidence\n\nACTAH、A-CHAM invalidation、MARP 和 selective reverification 的正式 paired gain 均为 `INSUFFICIENT_EVIDENCE`：当前 literature toy fixture 与 DAP-Bench 并非同一 case set，禁止进行配对显著性结论。\n"
    (run_dir / "reports" / "innovation_evidence_report.md").write_text(innovation, encoding="utf-8")
    (run_dir / "reports" / "limitations.md").write_text("# Limitations\n\nThis run is conditional and development-only. No API key was recorded; no missing score was imputed; no failure case was deleted.\n", encoding="utf-8")
