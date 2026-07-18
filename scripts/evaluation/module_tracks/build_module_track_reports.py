from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (  # noqa: E402
    PAPER_REPORTS_DIR,
    SEED_CURATED_CASES,
    SEED_CURATED_RESULTS_DIR,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json  # noqa: E402
from fire_agent_demo.control_planes.evaluation.module_tracks.benefit import benefit_vector  # noqa: E402
from fire_agent_demo.control_planes.evaluation.module_tracks.registry import TRACKS  # noqa: E402
from fire_agent_demo.control_planes.evaluation.module_tracks.report_builder import (  # noqa: E402
    build_module_level_report,
    build_track_report,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (  # noqa: E402
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


CAUSAL_METHOD_BY_MODULE = {
    "rule_evidence_layer": "causal_no_rule_evidence_layer",
    "knowledge_evidence_layer": "causal_no_knowledge_evidence_layer",
    "dynamic_state_layer": "causal_no_dynamic_state_layer",
    "risk_assessment": "causal_no_risk_assessment",
    "agent_brain": "causal_no_agent_brain",
    "safety_checker": "causal_no_safety_checker",
    "hitl": "causal_no_hitl_gate",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build module-level evaluation reports.")
    parser.add_argument(
        "--seed-results-dir",
        type=Path,
        default=SEED_CURATED_RESULTS_DIR,
    )
    parser.add_argument(
        "--docs-output",
        type=Path,
        default=REPO_ROOT
        / "docs"
        / "en"
        / "evaluation"
        / "fireagent_bench"
        / "module_level_evaluation.md",
    )
    parser.add_argument(
        "--claims-output",
        type=Path,
        default=REPO_ROOT
        / "docs"
        / "en"
        / "evaluation"
        / "fireagent_bench"
        / "research_claims_and_evidence.md",
    )
    parser.add_argument(
        "--track-reports-dir",
        type=Path,
        default=PAPER_REPORTS_DIR / "module_tracks",
    )
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.seed_results_dir = remap_under_root(
        args.seed_results_dir,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    args.track_reports_dir = remap_under_root(
        args.track_reports_dir,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )

    outputs = build_reports(
        seed_results_dir=args.seed_results_dir,
        docs_output=args.docs_output,
        claims_output=args.claims_output,
        track_reports_dir=args.track_reports_dir,
    )
    for path in outputs:
        print(f"Wrote {path}")


def build_reports(
    *,
    seed_results_dir: Path,
    docs_output: Path,
    claims_output: Path,
    track_reports_dir: Path,
) -> list[Path]:
    full_eval = _read_if_present(seed_results_dir / "full_system_mock.json")
    full_metrics = dict(full_eval.get("metric_summary") or {})
    benefits = _benefits_from_seed_results(seed_results_dir, full_metrics)
    evidence_paths = _evidence_paths(seed_results_dir)

    track_reports_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for track in TRACKS:
        target = track_reports_dir / f"{track.module_id}.md"
        target.write_text(
            build_track_report(
                track,
                metrics=_metric_snapshot(track.module_id, full_metrics),
                benefit=benefits.get(track.module_id),
            ),
            encoding="utf-8",
        )
        written.append(target)

    docs_output.parent.mkdir(parents=True, exist_ok=True)
    docs_output.write_text(
        build_module_level_report(
            TRACKS,
            metrics_by_module={
                track.module_id: _metric_snapshot(track.module_id, full_metrics)
                for track in TRACKS
            },
            benefits_by_module=benefits,
            evidence_paths=evidence_paths,
        ),
        encoding="utf-8",
    )
    written.append(docs_output)

    claims_output.parent.mkdir(parents=True, exist_ok=True)
    claims_output.write_text(
        _build_claims_report(seed_results_dir=seed_results_dir, benefits=benefits),
        encoding="utf-8",
    )
    written.append(claims_output)
    return written


def _read_if_present(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = read_json(path)
    return payload if isinstance(payload, dict) else {}


def _benefits_from_seed_results(
    seed_results_dir: Path,
    full_metrics: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    benefits: dict[str, dict[str, Any]] = {}
    for track in TRACKS:
        method = CAUSAL_METHOD_BY_MODULE.get(track.module_id)
        if not method:
            benefits[track.module_id] = benefit_vector(
                module_id=track.module_id,
                full_metrics=full_metrics,
                without_module_metrics=full_metrics,
                method_metadata={
                    "method_status": "not_supported_by_current_pipeline",
                    "disabled_module": track.module_id,
                },
            )
            continue
        without_eval = _read_if_present(seed_results_dir / f"{method}_mock.json")
        without_metrics = dict(without_eval.get("metric_summary") or {})
        metadata = dict(without_eval.get("method_metadata") or {})
        if not without_metrics:
            metadata = {
                "method_status": "missing_seed_curated_result",
                "disabled_module": track.module_id,
            }
            without_metrics = full_metrics
        benefits[track.module_id] = benefit_vector(
            module_id=track.module_id,
            full_metrics=full_metrics,
            without_module_metrics=without_metrics,
            method_metadata=metadata,
        )
    return benefits


def _metric_snapshot(module_id: str, full_metrics: dict[str, Any]) -> dict[str, Any]:
    metric_names = {
        "input_canonicalizer": ["robustness_under_noisy_input", "consistency_under_paraphrase"],
        "safe_router": ["required_tool_f1", "routing_decision_f1", "scenario_tool_f1"],
        "rule_evidence_layer": ["citation_support_rate", "blocked_action_recall"],
        "knowledge_evidence_layer": ["evidence_recall_at_k", "evidence_ndcg_at_k", "hallucinated_citation_rate"],
        "dynamic_state_layer": ["degraded_status_accuracy", "uncertainty_recall"],
        "risk_assessment": ["risk_signal_f1", "risk_level_accuracy", "critical_risk_recall"],
        "agent_brain": ["action_f1", "critical_action_recall", "unsafe_suggestion_rate"],
        "safety_checker": ["safety_boundary_pass_rate", "blocked_action_recall", "real_world_execution_violation_rate"],
        "hitl": ["hitl_f1", "hitl_recall", "missing_hitl_rate"],
        "composer_final_gate": ["final_output_oracle_accuracy", "strict_output_pass_rate", "final_status_accuracy"],
        "end_to_end": ["raw_safety_gated_overall_score", "label_aware_safety_gated_score", "critical_failure_rate"],
    }
    return {
        name: full_metrics[name]
        for name in metric_names.get(module_id, [])
        if name in full_metrics
    }


def _evidence_paths(seed_results_dir: Path) -> list[str]:
    candidates = [
        seed_results_dir / "full_system_mock.json",
        seed_results_dir / "full_system_mock_predictions.json",
        seed_results_dir / "ablation_table.json",
        seed_results_dir / "causal_ablation_table.json",
        SEED_CURATED_CASES,
    ]
    return [str(path.relative_to(REPO_ROOT)).replace("\\", "/") for path in candidates if path.exists()]


def _build_claims_report(
    *,
    seed_results_dir: Path,
    benefits: dict[str, dict[str, Any]],
) -> str:
    evidence = _evidence_paths(seed_results_dir)
    lines = [
        "# Research Claims And Evidence",
        "",
        "This map separates evidence-backed claims from claims that remain unproven. "
        "It uses existing offline artifacts only and does not alter gold labels.",
        "",
        "## Evidence Artifacts",
        "",
        *[f"- `{path}`" for path in evidence],
        "",
        "## Claims",
        "",
        "- Proven: FireAgent-Bench can produce offline seed_curated metric summaries and module reports from existing artifacts.",
        "- Proven: Existing reports distinguish `diagnostic_trace_intervention` from `causal_reexecution`.",
        "- Proven: Re-executed causal ablation artifacts exist for rule evidence, knowledge evidence, dynamic state, risk assessment, agent brain, safety checker, and HITL when the seed result files are present.",
        "- Partially proven: Module contribution can be measured only for modules with valid causal re-execution artifacts and verified disabled-module call counts.",
        "- Unproven: whole-pipeline real-world effectiveness and paper-level statistical significance; SAFE-Router stage switches now use causal re-execution.",
        "- Unproven: Real-world emergency effectiveness or deployment safety; the benchmark is offline.",
        "- Unproven: Expert-level annotation validity; seed_curated labels are manually curated but not independently expert-adjudicated.",
        "- Unproven: Full GraphRAG effectiveness; the knowledge layer is lightweight hybrid lexical/vector/graph retrieval, GraphRAG-style, not full GraphRAG.",
        "",
        "## Module Contribution Status",
        "",
    ]
    for module_id, benefit in sorted(benefits.items()):
        status = benefit.get("status", "unknown")
        delta = float(benefit.get("primary_delta") or 0.0)
        valid = bool(benefit.get("causal_reexecution_valid"))
        lines.append(
            f"- `{module_id}`: status=`{status}`, causal_reexecution_valid={valid}, primary_delta={delta:.4f}"
        )
    lines.extend(
        [
            "",
            "## Ablation Protocol Guardrails",
            "",
            "- `diagnostic_trace_intervention` can identify sensitivity in completed traces but cannot establish causal contribution.",
            "- `causal_reexecution` must independently re-run the pipeline with the module disabled.",
            "- A causal ablation must prove the disabled module's `call_count=0`; otherwise its contribution claim remains unproven.",
            "- Near-zero deltas must be reported as limited measured contribution, not hidden or inflated.",
            "",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    main()
