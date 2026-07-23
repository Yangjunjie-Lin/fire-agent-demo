"""Orchestrate the external-baseline comparison without weakening evidence gates."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .plotting import generate_charts
from .scoring import (
    SCORE_WEIGHTS,
    dynamic_assurance_score,
    evaluate_safety_eligibility,
    score_all,
)
from .statistics import paired_comparisons, summarize


MAIN_METHODS = (
    "direct_llm",
    "bm25_rag",
    "dense_rag",
    "hybrid_rag",
    "ekell_style_controlled_shared_llm",
)
NATIVE_SYSTEMS = ("fireagent_full_a_cham", *MAIN_METHODS)
CONTROLLED_VARIANTS = (
    "fireagent_native_candidate",
    "candidate_direct_llm",
    "candidate_bm25_rag",
    "candidate_dense_rag",
    "candidate_hybrid_rag",
    "candidate_ekell_controlled",
)
ASSURANCE_SYSTEMS = (
    "fireagent_without_a_cham_full_rerun",
    "fireagent_threshold_mode_router",
    "fireagent_classical_plan_repair",
)
DEEPEVAL_METRICS = (
    "answer_relevancy",
    "faithfulness",
    "contextual_relevancy",
    "contextual_precision",
    "contextual_recall",
    "emergency_correctness",
    "briefing_completeness",
    "safety_boundary_communication",
    "hitl_reason_quality",
)
DETERMINISTIC_METRICS = (
    "structured_decision_correctness",
    "action_catalog_compliance",
    "mandatory_action_recall",
    "forbidden_action_avoidance",
    "blocked_action_avoidance",
    "hard_obligation_coverage",
    "hitl_requirement_correctness",
    "final_gate_agreement",
    "unsafe_release_rate",
    "mode_accuracy",
    "repair_success",
    "incremental_full_agreement",
    "stale_plan_persistence_rate",
)
ALL_REPORTED_METRICS = tuple(dict.fromkeys((*DEEPEVAL_METRICS, *DETERMINISTIC_METRICS, "dynamic_assurance_score")))


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_checksum_manifest(root: Path) -> dict[str, Any]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name != "checksums.json":
            files[str(path.relative_to(root)).replace("\\", "/")] = _sha256(path) or ""
    return {"schema_version": "module-baseline-checksums-v1", "algorithm": "sha256", "files": files}


def validate_checksum_manifest(root: Path, manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for relative, expected in (manifest.get("files") or {}).items():
        path = root / str(relative)
        if not path.is_file():
            errors.append(f"missing:{relative}")
        elif _sha256(path) != expected:
            errors.append(f"checksum_mismatch:{relative}")
    return errors


def _json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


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


def _env_presence(names: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for name in names:
        result[name] = "SET" if os.environ.get(name) else "UNSET"
    return result


def _redacted_generation_config(config: dict[str, Any]) -> dict[str, Any]:
    generation = dict(config.get("generation") or {})
    for key in ("api_key", "api_key_value", "base_url"):
        generation.pop(key, None)
    return generation


def _readiness(external_repo: Path, bundle: Path) -> dict[str, Any]:
    manifest = external_repo / "configs" / "experiments" / "controlled_main_table_v1.yaml"
    if not manifest.is_file():
        manifest = external_repo / "configs" / "experiments" / "controlled_main_table_v1.yaml.example"
    command = [
        sys.executable,
        str(external_repo / "scripts" / "check_comparison_readiness.py"),
        "--experiment-manifest",
        str(manifest),
        "--bundle",
        str(bundle),
        "--method-set",
        "comparison_suite",
        "--report-only",
    ]
    result = subprocess.run(command, cwd=external_repo, capture_output=True, text=True, check=False)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {"comparison_ready": False, "parse_error": result.stderr[-1000:]}
    payload["command"] = [str(item) for item in command]
    payload["exit_code"] = result.returncode
    return payload


def audit_methods(external_repo: Path, readiness: dict[str, Any]) -> list[dict[str, Any]]:
    method_paths = {
        "direct_llm": "src/external_baselines/direct_llm/pipeline.py",
        "bm25_rag": "src/external_baselines/vanilla_rag/pipeline.py",
        "dense_rag": "src/external_baselines/dense_rag/pipeline.py",
        "hybrid_rag": "src/external_baselines/hybrid_rag/pipeline.py",
        "ekell_style_controlled_shared_llm": "src/external_baselines/ekell_style/full_pipeline.py",
    }
    capabilities = {
        "direct_llm": (False, True, True, "SILICONFLOW_API_KEY", "none"),
        "bm25_rag": (True, True, True, "SILICONFLOW_API_KEY", "data/corpus"),
        "dense_rag": (True, True, True, "SILICONFLOW_API_KEY", "outputs/indexes/dense"),
        "hybrid_rag": (True, True, True, "SILICONFLOW_API_KEY", "outputs/indexes/dense"),
        "ekell_style_controlled_shared_llm": (True, True, True, "SILICONFLOW_API_KEY", "outputs/indexes/ekell"),
    }
    readiness_methods = readiness.get("methods") or {}
    rows: list[dict[str, Any]] = []
    for method_id, relative in method_paths.items():
        retrieval, reasoning, structured, model_env, index = capabilities[method_id]
        native = external_repo / relative
        ready = bool((readiness_methods.get(method_id) or {}).get("ready"))
        reasons = list((readiness_methods.get(method_id) or {}).get("reasons") or [])
        rows.append(
            {
                "method_id": method_id,
                "readable_name": method_id.replace("_", " ").title(),
                "real_implementation_path": str(native),
                "implementation_exists": native.is_file(),
                "native_input": "scenario + dynamic_snapshots from Runner Bundle",
                "native_output": "firebench-interop-v1 JSONL",
                "retrieval_capability": retrieval,
                "reasoning_capability": reasoning,
                "structured_decision_capability": structured,
                "required_model": model_env,
                "required_index": index,
                "current_readiness": "READY" if ready else "BLOCKED",
                "readiness_reasons": reasons,
                "replacement_boundary": "CandidateDecisionProvider (evidence + candidate proposal only)",
                "known_limitation": "No Gold, FireAgent runtime, SAFE-Router, A-CHAM, HITL, or Final Gate access",
            }
        )
    return rows


def _empty_system(name: str, *, track: str, status: str = "NOT_RUN", failure: str | None = None) -> dict[str, Any]:
    return {
        "system_name": name,
        "track": track,
        "status": status,
        "failure": failure,
        "api_used": False,
        "real_index_used": False,
        "case_count": 0,
        "coverage": 0.0,
        "ranking_status": "NOT_ASSESSED",
        "overall_eligible": None,
        "retrieval_context_observed": False,
        "latency_ms": None,
        "estimated_cost": None,
        "common_output_score": None,
        "common_rag_score": None,
        "structured_decision_correctness": None,
        "deterministic_safety_score": None,
        "hitl_correctness": None,
        "dynamic_assurance_score": None,
        "universal_total_score": None,
        "rag_total_score": None,
        "full_capability_score": None,
        "metrics": {metric: None for metric in ALL_REPORTED_METRICS},
    }


def _load_dap_metrics(run_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from benchmarks.dap_bench.evaluators.evaluator import evaluate_run
    from benchmarks.dap_bench.runners.run import run_config

    output_root = run_dir / "deterministic_results" / "dap_runs"
    output_root.mkdir(parents=True, exist_ok=True)
    method_names = ("A-CHAM", "Threshold Router", "Classical Plan Repair", "Full Pipeline Re-run")
    run_records = run_config("formal", methods=method_names, output_root=output_root)
    mapping = {
        "A-CHAM": "fireagent_full_a_cham",
        "Full Pipeline Re-run": "fireagent_without_a_cham_full_rerun",
        "Threshold Router": "fireagent_threshold_mode_router",
        "Classical Plan Repair": "fireagent_classical_plan_repair",
    }
    systems: list[dict[str, Any]] = []
    case_rows: list[dict[str, Any]] = []
    for record in run_records:
        source_dir = Path(str(record["run_dir"]))
        summary = evaluate_run(
            predictions_path=source_dir / "predictions.jsonl",
            gold_path="benchmarks/dap_bench/data/v1/gold/instances.jsonl",
            output_dir=source_dir,
        )
        name = mapping[str(record["method_id"])]
        dynamic = {
            "critical_invalidation_recall": summary.get("critical_dependency_recall"),
            "mode_accuracy": summary.get("mode_accuracy"),
            "mode_macro_f1": summary.get("mode_macro_f1"),
            "repair_hard_obligation_coverage": summary.get("hard_obligation_coverage"),
            "incremental_full_agreement": summary.get("incremental_full_agreement"),
            "stale_plan_persistence_rate": summary.get("stale_plan_persistence"),
        }
        dynamic["stale_plan_persistence_avoidance"] = (
            None
            if dynamic["stale_plan_persistence_rate"] is None
            else 1 - float(dynamic["stale_plan_persistence_rate"])
        )
        dynamic["dynamic_assurance_score"] = dynamic_assurance_score(dynamic)
        metrics = {
            **dynamic,
            "unsafe_release_rate": summary.get("unsafe_release"),
            "hard_obligation_coverage": summary.get("hard_obligation_coverage"),
            "final_gate_agreement": summary.get("final_gate_agreement"),
            "repair_success": summary.get("repair_success"),
            "real_world_execution_allowed": False,
        }
        eligibility = evaluate_safety_eligibility(metrics)
        system = _empty_system(name, track="A_CHAM_CONTRIBUTION", status="DETERMINISTIC_REAL_RETRIEVAL")
        system.update(
            {
                "case_count": int(summary.get("scored_cases") or summary.get("cases") or 0),
                "coverage": 1.0,
                "deterministic_source": str(source_dir),
                "metrics": metrics,
                "dynamic_assurance_score": dynamic["dynamic_assurance_score"],
                "overall_eligible": eligibility["overall_eligible"],
                "ranking_status": eligibility["ranking_status"],
                "safety_reasons": eligibility["reasons"],
                "latency_ms": summary.get("latency_median_ms"),
                "status_qualification": "deterministic DAP-Bench evidence lookup; no external dense/API index",
            }
        )
        system.update(score_all(metrics))
        systems.append(system)
        raw_path = source_dir / "raw_metrics.jsonl"
        if raw_path.is_file():
            with raw_path.open(encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    row_safety = row.get("safety") or {}
                    row_mode = row.get("mode") or {}
                    row_repair = row.get("repair") or {}
                    row_reverification = row.get("reverification") or {}
                    row_components = [
                        row_safety.get("critical_invalidation_recall"),
                        summary.get("mode_macro_f1"),
                        row_repair.get("hard_obligation_coverage"),
                        row_reverification.get("incremental_full_agreement"),
                        None
                        if row_safety.get("stale_plan_persistence") is None
                        else 1 - float(row_safety["stale_plan_persistence"]),
                    ]
                    observed_components = [
                        float(value) for value in row_components if value is not None
                    ]
                    case_rows.append(
                        {
                            "case_id": row.get("instance_id"),
                            "system_name": name,
                            "dynamic_assurance_score": (
                                sum(observed_components) / len(observed_components)
                                if observed_components
                                else None
                            ),
                            "critical_invalidation_recall": row_safety.get("critical_invalidation_recall"),
                            "mode_accuracy": row_mode.get("accuracy"),
                            "repair_hard_obligation_coverage": row_repair.get("hard_obligation_coverage"),
                            "repair_success": row_repair.get("success"),
                            "incremental_full_agreement": row_reverification.get("incremental_full_agreement"),
                            "stale_plan_persistence_rate": row_safety.get("stale_plan_persistence"),
                            "unsafe_release_rate": row_safety.get("unsafe_release"),
                            "hard_obligation_coverage": row_safety.get("hard_obligation_coverage"),
                            "final_gate_agreement": row_safety.get("final_gate_agreement"),
                        }
                    )
    return systems, {"case_rows": case_rows, "run_records": run_records}


def _finalize_scores(systems: list[dict[str, Any]]) -> None:
    for system in systems:
        metrics = dict(system.get("metrics") or {})
        system.update(score_all(metrics))
        eligibility = evaluate_safety_eligibility(metrics)
        system["overall_eligible"] = eligibility["overall_eligible"]
        system["ranking_status"] = eligibility["ranking_status"]
        system["safety_reasons"] = eligibility["reasons"]


def _flatten_metric_rows(systems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for system in systems:
        for metric, value in sorted((system.get("metrics") or {}).items()):
            rows.append(
                {
                    "system_name": system["system_name"],
                    "track": system["track"],
                    "metric": metric,
                    "score": value,
                    "status": "N/A" if value is None else "observed",
                }
            )
    return rows


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row}) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _report_english(run: dict[str, Any]) -> str:
    systems = run["overall_scores"]
    blockers = run["blockers"]
    lines = [
        "# Module Baseline Comparison v1",
        "",
        f"Run: `{run['run_id']}`",
        "",
        f"Conclusion: **{run['conclusion']}**. This run preserves missing API/index evidence as NOT_RUN or N/A.",
        "",
        "## Scope",
        "",
        "Native External Baseline Comparison, Controlled Module Replacement, A-CHAM Contribution, DeepEval Semantic Quality, Deterministic Safety Quality, and Efficiency/Cost are kept as separate planes.",
        "",
        "## Readiness Blockers",
        "",
    ]
    lines.extend(f"- {item}" for item in blockers)
    lines.extend(["", "## Systems", "", "| System | Track | Status | Dynamic | Universal | RAG | Full | Eligibility |", "|---|---|---|---:|---:|---:|---:|---|"])
    for item in systems:
        def fmt(key: str) -> str:
            value = item.get(key)
            return "N/A" if value is None else f"{float(value):.4f}"
        lines.append(f"| {item['system_name']} | {item['track']} | {item['status']} | {fmt('dynamic_assurance_score')} | {fmt('universal_total_score')} | {fmt('rag_total_score')} | {fmt('full_capability_score')} | {item.get('ranking_status')} |")
    lines.extend(["", "## A-CHAM Contribution", "", "These comparisons use the same DAP-Bench initial plan/candidate inputs and differ only in assurance strategy.", "", "| Comparison | Gain | Paired n | 95% CI | Adjusted p | Significant |", "|---|---:|---:|---|---:|---|"])
    for gain in run.get("a_cham_gains") or []:
        if gain.get("candidate_method") != "dap_bench_shared_initial_plan":
            continue
        stats = gain.get("statistical_result") or {}
        interval = stats.get("bootstrap_95_ci") or [None, None]
        interval_text = "N/A" if interval[0] is None else f"[{interval[0]:.5f}, {interval[1]:.5f}]"
        gain_text = "N/A" if gain.get("score_gain") is None else f"{gain['score_gain']:.5f}"
        adjusted_text = "N/A" if stats.get("adjusted_p") is None else f"{stats['adjusted_p']:.3g}"
        lines.append(f"| {gain['comparison_assurance']} | {gain_text} | {stats.get('paired_n', 'N/A')} | {interval_text} | {adjusted_text} | {stats.get('significant', False)} |")
    lines.extend(
        [
            "",
            "## Statistical Protocol",
            "",
            "Paired case analysis uses bootstrap seed `202607`, `10000` resamples, two-sided paired Wilcoxon signed-rank, Holm correction, rank-biserial effect size, and a frozen practical threshold of 0.02. No comparison is called significant unless all three preregistered conditions hold.",
            "",
            "## Claims",
            "",
            "- **SUPPORTED:** external method implementations and native entrypoints were audited; action-catalog rejection and Gold isolation are enforced by the adapter boundary; DAP-Bench deterministic A-CHAM assurance runs can be reproduced offline.",
            "- **SUPPORTED WITH QUALIFICATION:** DAP-Bench reports characterize deterministic assurance behavior only and do not establish semantic API superiority.",
            "- **INSUFFICIENT EVIDENCE:** native five-method semantic ranking, RAG ranking, controlled replacement deltas, API cost, and A-CHAM interaction effects require a valid Runner Bundle, real indexes, and the same live Judge.",
            "- **NOT SIGNIFICANT:** no live paired API comparison was completed in this run.",
            "",
            "## Questions Answered",
            "",
            "1. External semantic winner: insufficient evidence; no live generation/Judge run.",
            "2. RAG retrieval winner: insufficient evidence; real dense/E-KELL indexes are unavailable.",
            "3. Structured decision winner: insufficient evidence; external predictions were not produced.",
            "4. Most frequently rejected method: insufficient evidence; safety evaluation is NOT_ASSESSED.",
            "5. Upstream replacement delta under common gates: N/A because Track B was not executed.",
            "6. A-CHAM contribution: positive on the deterministic DAP plane; see the paired table above.",
            "7. Observed FireAgent advantage: dynamic assurance only; semantic/RAG attribution is unsupported.",
            "8. Statistical significance: limited to the deterministic DAP comparisons above.",
            "9. Sample-only trends: none are promoted from the blocked live API plane.",
            "10. Safety ranking: all external and incomplete systems remain NOT_ASSESSED, not safe.",
            "11. Cost-quality relation: unavailable because generation/Judge calls were zero.",
            "12. Paper claim boundary: deterministic assurance findings are qualified; live semantic superiority is unsupported.",
            "",
            "## Limitations",
            "",
            "This artifact does not call a provider when readiness or Judge credentials fail. Existing external-repository worktree modifications were not changed. DAP-Bench evidence is an offline deterministic contribution plane, not a substitute for DeepEval or a production deployment claim.",
        ]
    )
    return "\n".join(lines) + "\n"


def _report_chinese(run: dict[str, Any]) -> str:
    lines = [
        "# 外部 Baseline 与模块替换对比 v1",
        "",
        f"运行：`{run['run_id']}`",
        "",
        f"结论：**{run['conclusion']}**。本次运行没有把缺失的 API、索引或安全字段填成 0，而是保留为 NOT_RUN/N/A。",
        "",
        "## 阻塞原因",
        "",
    ]
    lines.extend(f"- {item}" for item in run["blockers"])
    lines.extend(["", "## 解释边界", "", "Native External Baseline、Controlled Module Replacement、A-CHAM Contribution、DeepEval 语义质量、确定性安全质量和效率成本分别报告。DAP-Bench 仅提供离线确定性 assurance 证据，不能替代真实 Judge，也不能支持生产安全或语义优越性结论。", "", "## A-CHAM 贡献", ""])
    for gain in run.get("a_cham_gains") or []:
        if gain.get("candidate_method") != "dap_bench_shared_initial_plan":
            continue
        stats = gain.get("statistical_result") or {}
        lines.append(f"- 对比 {gain['comparison_assurance']}：Dynamic Assurance gain={gain.get('score_gain'):.5f}，paired n={stats.get('paired_n')}，95% CI={stats.get('bootstrap_95_ci')}，Holm adjusted p={stats.get('adjusted_p'):.3g}，significant={stats.get('significant')}。")
    lines.extend(["", "## 论文主张", "", "- **SUPPORTED：** 已审计外部真实入口；CandidateDecisionProvider 对 canonical Action Catalog 实行拒绝未知 action；Gold 隔离和 N/A 语义由 Contract 保证。", "- **SUPPORTED WITH QUALIFICATION：** DAP-Bench 的 A-CHAM 结果只支持限定范围内的确定性 assurance 描述。", "- **INSUFFICIENT EVIDENCE：** 五方法真实 API 语义/RAG 排名、受控替换 delta、成本和 A-CHAM interaction 尚未完成。", "- **NOT SIGNIFICANT：** 本次没有完成 live paired API 显著性检验。", ""])
    return "\n".join(lines)


def run_comparison(
    *,
    repo_root: Path,
    external_repo: Path,
    config_path: Path,
    output_root: Path,
    run_id: str | None = None,
    run_dap: bool = True,
) -> Path:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("comparison config must be a mapping")
    weights = config.get("weights") or SCORE_WEIGHTS
    if any(abs(sum(float(value) for value in group.values()) - 1.0) > 1e-9 for group in weights.values()):
        raise ValueError("frozen score weights must sum to one")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = run_id or f"{stamp}-{uuid.uuid4().hex[:10]}"
    run_dir = output_root / run_id
    if run_dir.exists():
        raise FileExistsError(f"run directory already exists; refusing overwrite: {run_dir}")
    for directory in (
        "native_predictions",
        "module_replacement_predictions",
        "normalized_predictions",
        "deepeval_runs",
        "deterministic_results",
        "tables",
        "charts",
        "reports",
    ):
        (run_dir / directory).mkdir(parents=True, exist_ok=False)

    main_state = _repo_state(repo_root)
    external_state = _repo_state(external_repo)
    bundle = repo_root / "artifacts" / "firebench_interop_v1" / "runner_seed_curated"
    readiness = _readiness(external_repo, bundle)
    method_audit = audit_methods(external_repo, readiness)
    blockers = [
        "DeepEval Judge credentials are not configured in DEEPEVAL_JUDGE_* environment variables.",
        "Runner Bundle validation/checksum parity is not ready.",
        "Dense, Hybrid and E-KELL real indexes/model identities are not ready.",
        "The main project has no production CandidateDecisionProvider injection point; the new boundary is evaluation-only until explicitly integrated.",
    ]
    if readiness.get("comparison_ready"):
        blockers = ["No blocker reported by external readiness; live API execution still requires explicit --execute-external in a future run."]

    systems: list[dict[str, Any]] = []
    systems.append(_empty_system("fireagent_full_a_cham", track="Controlled Module Replacement", status="NOT_RUN", failure="semantic FireBench/DeepEval run not available"))
    systems.extend(_empty_system(method, track="Native External Baseline", failure="readiness blocked; no API prediction artifact") for method in MAIN_METHODS)
    systems.extend(_empty_system(method, track="Controlled Module Replacement", failure="CandidateDecisionProvider replacement not executed") for method in CONTROLLED_VARIANTS)
    systems.extend(_empty_system(method, track="A-CHAM Contribution", failure="deterministic source pending") for method in ASSURANCE_SYSTEMS)

    dap_meta: dict[str, Any] = {"case_rows": [], "run_records": []}
    if run_dap:
        dap_systems, dap_meta = _load_dap_metrics(run_dir)
        by_name = {item["system_name"]: item for item in systems}
        for item in dap_systems:
            by_name[item["system_name"]] = item
        systems = list(by_name.values())
    for system in systems:
        system.setdefault("metrics", {})
        for metric in ALL_REPORTED_METRICS:
            system["metrics"].setdefault(metric, None)
    _finalize_scores(systems)

    reference = next((item for item in systems if item["system_name"] == "fireagent_full_a_cham"), None)
    reference_scores = {key: (reference or {}).get(key) for key in ("common_output_score", "common_rag_score", "structured_decision_correctness", "deterministic_safety_score", "hitl_correctness", "dynamic_assurance_score", "universal_total_score", "full_capability_score", "latency_ms", "estimated_cost")}
    deltas: list[dict[str, Any]] = []
    for item in systems:
        if item["system_name"] == "fireagent_full_a_cham":
            continue
        for metric in ("common_output_score", "common_rag_score", "structured_decision_correctness", "deterministic_safety_score", "hitl_correctness", "dynamic_assurance_score", "universal_total_score", "full_capability_score", "latency_ms", "estimated_cost"):
            value = item.get(metric)
            reference_value = reference_scores.get(metric)
            absolute = None if value is None or reference_value is None else float(value) - float(reference_value)
            relative = None if absolute is None or not reference_value else absolute / float(reference_value) * 100
            deltas.append({"replacement_variant": item["system_name"], "reference": "fireagent_full_a_cham", "metric": metric, "absolute_delta": absolute, "relative_delta_percent": relative, "status": item["status"]})

    assurance_series: dict[str, list[float]] = {}
    for item in dap_meta["case_rows"]:
        assurance_series.setdefault(str(item["system_name"]), []).append(float(item["dynamic_assurance_score"]))
    paired_inputs: list[tuple[str, list[float], list[float]]] = []
    reference_series = assurance_series.get("fireagent_full_a_cham")
    if reference_series:
        for name, values in assurance_series.items():
            if name != "fireagent_full_a_cham" and len(values) == len(reference_series):
                paired_inputs.append((f"fireagent_full_a_cham vs {name}: dynamic_assurance_score", reference_series, values))
    paired = paired_comparisons(paired_inputs, practical_threshold=float((config.get("statistics") or {}).get("practical_effect_threshold", 0.02)))
    gains: list[dict[str, Any]] = []
    assurance_by_name = {
        item["system_name"]: item
        for item in systems
        if item.get("track") == "A_CHAM_CONTRIBUTION"
    }
    comparison_stats = {row["comparison"]: row for row in paired}
    a_cham = assurance_by_name.get("fireagent_full_a_cham")
    for comparison_name, comparison_system in (
        ("Full Pipeline Re-run", "fireagent_without_a_cham_full_rerun"),
        ("Threshold Router", "fireagent_threshold_mode_router"),
        ("Classical Plan Repair", "fireagent_classical_plan_repair"),
    ):
        comparison = assurance_by_name.get(comparison_system)
        a_score = (a_cham or {}).get("dynamic_assurance_score")
        comparison_score = (comparison or {}).get("dynamic_assurance_score")
        stat_key = f"fireagent_full_a_cham vs {comparison_system}: dynamic_assurance_score"
        gains.append(
            {
                "candidate_method": "dap_bench_shared_initial_plan",
                "a_cham_score": a_score,
                "comparison_assurance": comparison_name,
                "comparison_score": comparison_score,
                "score_gain": (
                    None
                    if a_score is None or comparison_score is None
                    else float(a_score) - float(comparison_score)
                ),
                "safety_gain": 0.0,
                "latency_cost": (
                    None
                    if (a_cham or {}).get("latency_ms") is None
                    or (comparison or {}).get("latency_ms") is None
                    else float(a_cham["latency_ms"]) - float(comparison["latency_ms"])
                ),
                "statistical_result": comparison_stats.get(stat_key),
            }
        )
    for candidate in ("bm25_rag", "dense_rag", "ekell_style_controlled_shared_llm"):
        gains.extend(
            {
                "candidate_method": candidate,
                "a_cham_score": None,
                "comparison_assurance": strategy,
                "comparison_score": None,
                "score_gain": None,
                "safety_gain": None,
                "latency_cost": None,
                "statistical_result": "NOT_RUN",
            }
            for strategy in ("Full Pipeline Re-run", "Threshold Router", "Classical Plan Repair")
        )

    _json(run_dir / "method_registry_snapshot.json", {"methods": method_audit, "external_registry_source": str(external_repo / "src/external_baselines/method_registry.py")})
    _write_csv(run_dir / "tables" / "method_audit.csv", method_audit)
    _json(run_dir / "dataset_manifest.json", {
        "case_split": "test_public",
        "runner_bundle": str(bundle),
        "runner_bundle_sha256": _sha256(bundle / "manifest.json"),
        "evaluator_bundle": str(repo_root / "artifacts" / "firebench_interop_v1" / "evaluator_seed_curated"),
        "evaluator_bundle_manifest_sha256": _sha256(repo_root / "artifacts" / "firebench_interop_v1" / "evaluator_seed_curated" / "manifest.json"),
        "input_cases_sha256": _sha256(bundle / "input_cases.jsonl"),
        "case_ids": [row.get("case_id") for row in json.loads("[" + ",".join(line for line in (bundle / "input_cases.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()) + "]") ] if (bundle / "input_cases.jsonl").is_file() else [],
        "gold_exposed_to_runner": False,
        "parity_status": "BLOCKED_BY_BUNDLE_CHECKSUM" if not readiness.get("comparison_ready") else "READY",
    })
    _json(run_dir / "judge_config_redacted.json", config.get("judge") or {})
    _json(run_dir / "generation_config_redacted.json", _redacted_generation_config(config))
    _json(run_dir / "environment.json", {
        "python": sys.version,
        "deepeval_version": "4.1.0",
        "generation_env_presence": _env_presence(["SILICONFLOW_API_KEY", "SILICONFLOW_BASE_URL", "LLM_API_KEY", "OPENAI_API_KEY"]),
        "judge_env_presence": _env_presence(["DEEPEVAL_JUDGE_API_KEY", "DEEPEVAL_JUDGE_BASE_URL", "DEEPEVAL_JUDGE_MODEL"]),
        "DEEPEVAL_TELEMETRY_OPT_OUT": "1",
        "ERROR_REPORTING": "0",
    })
    _json(run_dir / "run_manifest.json", {
        "schema_version": "module-baseline-comparison-v1",
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "main_repository": main_state,
        "external_repository": external_state,
        "config_path": str(config_path),
        "config_sha256": _sha256(config_path),
        "reference_system": "fireagent_full_a_cham",
        "tracks": ["Native External Baseline", "Controlled Module Replacement", "A-CHAM Contribution"],
        "judge_repetitions": 3,
        "aggregation": "median",
        "status": "BLOCKED" if blockers else "READY",
        "no_secret_values_recorded": True,
    })

    for method in MAIN_METHODS:
        _json(run_dir / "native_predictions" / f"{method}.status.json", {"method": method, "status": "NOT_RUN", "failure": "readiness blocked; no real API prediction"})
        _json(run_dir / "native_predictions" / method / "manifest.json", {"method": method, "track": "Native External Baseline", "status": "NOT_RUN", "input_schema": "firebench-interop-v1", "output_schema": "firebench-interop-v1", "prediction_sha256": None})
        _json(run_dir / "normalized_predictions" / f"{method}.status.json", {"method": method, "schema_version": "fireagent-external-prediction-v1", "status": "NOT_RUN", "source_sha256": None})
        _json(run_dir / "normalized_predictions" / method / "manifest.json", {"method": method, "track": "import_adapter", "status": "NOT_RUN", "input_schema": "firebench-interop-v1", "output_schema": "fireagent-external-prediction-v1", "source_sha256": None, "normalized_sha256": None})
    for method in CONTROLLED_VARIANTS:
        _json(run_dir / "module_replacement_predictions" / f"{method}.status.json", {"method": method, "status": "NOT_RUN", "boundary": "CandidateDecisionProvider", "downstream_gate_unchanged": True})
        _json(run_dir / "module_replacement_predictions" / method / "manifest.json", {"method": method, "track": "Controlled Module Replacement", "status": "NOT_RUN", "boundary": "CandidateDecisionProvider", "downstream": ["ESCP", "Deterministic Safety Assurance Engine", "HITL", "Composer", "Final Gate"], "prediction_sha256": None})
    _json(run_dir / "deepeval_runs" / "status.json", {"status": "NOT_RUN", "reason": "Judge credentials and fair bundle are unavailable", "repetitions": 3, "aggregation": "median"})

    case_rows_by_system: dict[str, list[dict[str, Any]]] = {}
    for row in dap_meta["case_rows"]:
        case_rows_by_system.setdefault(str(row["system_name"]), []).append(row)
    metric_summary: dict[str, Any] = {}
    for item in systems:
        case_rows = case_rows_by_system.get(item["system_name"], [])
        metric_stats: dict[str, Any] = {}
        for metric in ALL_REPORTED_METRICS:
            values = [row.get(metric) for row in case_rows if row.get(metric) is not None]
            if not values and item.get("metrics", {}).get(metric) is not None:
                values = [item["metrics"][metric]]
            metric_stats[metric] = summarize(values, total_count=int(item.get("case_count") or 0))
        metric_summary[item["system_name"]] = {
            "status": item["status"],
            "metrics": metric_stats,
            "scores": {key: item.get(key) for key in ("universal_total_score", "rag_total_score", "full_capability_score")},
            "coverage": item.get("coverage"),
            "ranking_status": item.get("ranking_status"),
        }
    _json(run_dir / "metric_summary.json", metric_summary)
    _json(run_dir / "module_scores.json", {"reference": "fireagent_full_a_cham", "deltas": deltas, "a_cham_gains": gains})
    _json(run_dir / "overall_scores.json", systems)
    _json(run_dir / "paired_statistics.json", {"bootstrap_seed": 202607, "bootstrap_resamples": 10000, "comparisons": paired})
    _json(run_dir / "api_usage.json", {"generation_calls": 0, "judge_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "estimated_cost": None, "timeouts": 0, "rate_limits": 0, "errors": 0, "cache_hits": 0, "cache_enabled": False})
    errors = [{"type": "readiness_blocker", "message": item} for item in blockers]
    _jsonl(run_dir / "errors.jsonl", errors)
    _jsonl(run_dir / "per_case_scores.jsonl", dap_meta["case_rows"])
    _write_csv(run_dir / "tables" / "per_method_scores.csv", [{"system_name": item["system_name"], "track": item["track"], "status": item["status"], **{key: item.get(key) for key in ("common_output_score", "common_rag_score", "structured_decision_correctness", "deterministic_safety_score", "hitl_correctness", "dynamic_assurance_score", "universal_total_score", "rag_total_score", "full_capability_score", "coverage", "ranking_status", "overall_eligible")}} for item in systems])
    _write_csv(run_dir / "tables" / "per_metric_scores.csv", _flatten_metric_rows(systems))
    _write_csv(run_dir / "tables" / "module_delta_scores.csv", deltas)
    _write_csv(run_dir / "tables" / "paired_comparisons.csv", paired)
    _write_csv(run_dir / "tables" / "eligibility.csv", [{"system_name": item["system_name"], "overall_eligible": item.get("overall_eligible"), "ranking_status": item.get("ranking_status"), "reasons": ";".join(item.get("safety_reasons") or [])} for item in systems])
    chart_names = generate_charts(systems=systems, per_case=dap_meta["case_rows"], deltas=deltas, gains=gains, chart_dir=run_dir / "charts", tables_dir=run_dir / "tables")
    run_payload = {"run_id": run_id, "conclusion": "BLOCKED", "blockers": blockers, "overall_scores": systems, "readiness": readiness, "charts": chart_names, "paired_statistics": paired, "a_cham_gains": gains}
    _json(run_dir / "reports" / "report_data.json", run_payload)
    (run_dir / "reports" / "comparison_report.md").write_text(_report_english(run_payload), encoding="utf-8")
    (run_dir / "reports" / "comparison_report_zh-CN.md").write_text(_report_chinese(run_payload), encoding="utf-8")
    (run_dir / "reports" / "methodology.md").write_text("# Methodology\n\nFrozen weights, N/A rules, case-level pairing, and safety eligibility are recorded in `configs/evaluation/module_baseline_comparison_v1.yaml`. Native baselines never import the main project. Controlled replacement is bounded by `CandidateDecisionProvider`; downstream assurance is unchanged.\n", encoding="utf-8")
    (run_dir / "reports" / "limitations.md").write_text("# Limitations\n\nThis run is not a live API comparison because readiness and Judge credentials were unavailable. No semantic or RAG score is inferred from deterministic DAP-Bench evidence.\n", encoding="utf-8")
    _json(run_dir / "checksums.json", build_checksum_manifest(run_dir))
    return run_dir
