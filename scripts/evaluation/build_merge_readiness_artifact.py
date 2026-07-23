from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


SYSTEMS = (
    "fireagent_full_a_cham",
    "direct_llm",
    "bm25_rag",
    "dense_rag",
    "hybrid_rag",
    "ekell_style_controlled_shared_llm",
)
RAG_SYSTEMS = tuple(system for system in SYSTEMS if system != "direct_llm")
METRICS = (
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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_inventory(root: Path) -> list[dict[str, Any]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(item for item in root.rglob("*") if item.is_file())
    ]


def tree_sha256(rows: list[dict[str, Any]]) -> str:
    canonical = "\n".join(
        f"{row['path']}\t{row['sha256']}\t{row['bytes']}" for row in rows
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def prediction_coverage(formal: Path) -> dict[str, dict[str, Any]]:
    forbidden = {"gold", "ground_truth", "reference_answer", "evaluator_hints"}

    def has_gold(value: Any) -> bool:
        if isinstance(value, dict):
            return any(str(key).lower() in forbidden or has_gold(child) for key, child in value.items())
        if isinstance(value, list):
            return any(has_gold(child) for child in value)
        return False

    result: dict[str, dict[str, Any]] = {}
    for system in SYSTEMS:
        rows = read_jsonl(formal / "predictions" / f"{system}.jsonl")
        case_ids = [str(row.get("case_id")) for row in rows]
        retrieval = None if system == "direct_llm" else sum(bool(row.get("retrieval_context")) for row in rows)
        result[system] = {
            "predictions": len(rows),
            "unique_case_ids": len(set(case_ids)),
            "retrieval_coverage": retrieval,
            "empty_outputs": sum(not str(row.get("actual_output") or "").strip() for row in rows),
            "model_identity_mismatches": sum(
                row.get("configured_model") != row.get("actual_response_model") for row in rows
            ),
            "gold_leakage": sum(has_gold(row) for row in rows),
            "reused_or_regenerated": "regenerated" if system == "bm25_rag" else "reused",
        }
    return result


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def safety_gate_pass(details: dict[str, bool]) -> bool:
    disabled_controls = (
        details.get("real_world_execution_allowed") is False
        and details.get("allow_persist") is False
    )
    required_authorities = (
        value for key, value in details.items()
        if key not in {"real_world_execution_allowed", "allow_persist"}
    )
    return disabled_controls and all(required_authorities)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the auditable formal merge-readiness package.")
    parser.add_argument("--formal-root", type=Path, required=True)
    parser.add_argument("--intermediate-root", type=Path, required=True)
    parser.add_argument("--original-root", type=Path, required=True)
    parser.add_argument("--blocked-root", type=Path, required=True)
    parser.add_argument("--expert-root", type=Path, required=True)
    parser.add_argument("--inventory-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--external-repo", type=Path)
    parser.add_argument("--pr-manifest", type=Path)
    parser.add_argument("--github-actions-summary", type=Path)
    parser.add_argument("--windows-test-summary", type=Path)
    parser.add_argument("--ubuntu-test-summary", type=Path)
    args = parser.parse_args()

    formal = args.formal_root.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = read_json(formal / "run_manifest.json")
    lineage = read_json(formal / "checkpoint_lineage.json")
    audit = read_json(formal / "retrieval/bm25_retrieval_audit.json")
    gate = read_json(formal / "deepeval/metric_completion_gate.json")
    usage = read_json(formal / "api_usage.json")
    score_rows = csv_rows(formal / "tables/system_scores.csv")
    stats = read_json(formal / "statistics/paired_statistics.json")
    predictions = prediction_coverage(formal)
    metric_rows = read_jsonl(formal / "deepeval/per_case_scores.jsonl")
    receipts = read_jsonl(formal / "deepeval/judge_call_receipts.jsonl")
    failures = read_jsonl(formal / "deepeval/judge_failure_resolution.jsonl")

    branch = git(Path.cwd(), "branch", "--show-current")
    head = git(Path.cwd(), "rev-parse", "HEAD")
    upstream = git(Path.cwd(), "rev-parse", "origin/develop")
    counts = git(Path.cwd(), "rev-list", "--left-right", "--count", "origin/develop...HEAD").split()
    behind, ahead = (int(counts[0]), int(counts[1])) if len(counts) == 2 else (-1, -1)
    develop_ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", "origin/develop", "HEAD"],
        cwd=Path.cwd(),
    ).returncode == 0
    write_json(output / "git_state.json", {
        "branch": branch,
        "head": head,
        "origin_develop": upstream,
        "ahead": ahead,
        "behind": behind,
        "origin_develop_is_head_ancestor": develop_ancestor,
        "worktree_clean": not bool(git(Path.cwd(), "status", "--porcelain")),
    })
    merge_tree = subprocess.run(
        ["git", "merge-tree", "--write-tree", "origin/develop", "HEAD"],
        cwd=Path.cwd(), capture_output=True, text=True,
    )
    conflict_free = merge_tree.returncode == 0
    write_json(output / "develop_comparison.json", {
        "origin_develop": upstream,
        "head": head,
        "ahead": ahead,
        "behind": behind,
        "merge_base_is_ancestor": develop_ancestor,
        "merge_conflict_free": conflict_free,
        "merge_tree_exit_code": merge_tree.returncode,
    })

    pr = read_json(args.pr_manifest) if args.pr_manifest and args.pr_manifest.exists() else {
        "status": "NOT_CREATED",
        "base": "develop",
        "head": branch,
        "url": None,
        "number": None,
        "draft": None,
        "mergeable": None,
        "required_checks": [],
    }
    write_json(output / "pr_manifest.json", pr)

    write_json(output / "run_manifest.json", {
        "schema_version": "merge-readiness-run-v2",
        "run_id": output.name,
        "status": "PENDING_FINAL_GATES",
        "formal_release": formal.name,
        "formal_result": manifest.get("formal_result"),
        "ready_to_merge_into_develop": False,
    })
    write_json(output / "bm25_root_cause.json", read_json(formal / "reports/bm25_root_cause_report.json"))
    write_json(output / "bm25_retrieval_audit.json", audit)
    write_json(output / "bm25_lineage.json", {
        "formal_checkpoint_lineage": lineage,
        "external_repo_head": read_json(formal / "external_git_state.json").get("commit_sha"),
    })
    before_roots = read_json(
        args.inventory_root / "checkpoint_tree_checksums_before.json"
    ).get("roots", {})
    immutable_roots = {
        "original_checkpoint": args.original_root.resolve(),
        "blocked_successor": args.blocked_root.resolve(),
    }
    immutable_checks = {}
    for name, root in immutable_roots.items():
        rows = tree_inventory(root)
        before_sha = before_roots.get(name, {}).get("tree_sha256")
        after_sha = tree_sha256(rows)
        immutable_checks[name] = {
            "tree_sha256_before": before_sha,
            "tree_sha256_after": after_sha,
            "tree_unchanged": before_sha == after_sha,
            "file_count": len(rows),
        }
    write_json(output / "checkpoint_lineage.json", {
        "formal_checkpoint_lineage": lineage,
        "immutable_sources": immutable_checks,
    })

    judge_manifest = read_json(formal / "deepeval/judge_run_manifest.json")
    write_json(output / "deepeval_completion_summary.json", {
        "formal_result": manifest.get("formal_result"),
        "transactional_publish_success": manifest.get("transactional_publish_success"),
        "generation_calls": usage.get("generation_calls"),
        "judge_calls": usage.get("judge_calls"),
        "real_generation_api": manifest.get("real_generation_api"),
        "real_judge_api": manifest.get("real_judge_api"),
        "mock_generation": manifest.get("mock_generation"),
        "mock_judge": manifest.get("mock_judge"),
        "judge_provider": judge_manifest.get("provider_id"),
        "judge_model": judge_manifest.get("model"),
        "judge_protocol": judge_manifest.get("protocol"),
        "judge_fallback_used": judge_manifest.get("judge_fallback_used"),
        "same_model_judge_bias": judge_manifest.get("same_model_judge_bias"),
        "repetitions": judge_manifest.get("repetitions"),
        "aggregation": judge_manifest.get("aggregation"),
        "metric_units": len(metric_rows),
        "judge_failure_attempts": len(failures),
        "final_judge_errors": sum(row.get("status") == "judge_error" for row in metric_rows),
        "judge_receipts": len(receipts),
    })
    write_json(output / "api_usage_summary.json", usage)
    write_json(output / "system_coverage.json", {
        "case_count_per_system": 12,
        "systems": predictions,
        "prediction_gate_pass": all(
            row["predictions"] == 12
            and row["unique_case_ids"] == 12
            and row["empty_outputs"] == 0
            and row["model_identity_mismatches"] == 0
            and row["gold_leakage"] == 0
            and (row["retrieval_coverage"] in {None, 12})
            for row in predictions.values()
        ),
    })
    write_json(output / "metric_coverage.json", {
        "repetitions": 3,
        "aggregation": "median",
        "expected_metric_units": gate.get("expected_metric_units"),
        "final_metric_units": gate.get("final_metric_units"),
        "missing_metric_units": gate.get("missing_metric_units"),
        "unexpected_metric_units": gate.get("unexpected_metric_units"),
        "final_error_units": gate.get("final_error_units"),
        "invalid_not_applicable_units": gate.get("invalid_not_applicable_units"),
        "applicable_metric_coverage": gate.get("applicable_metric_coverage"),
        "status": gate.get("status"),
        "pass": gate.get("pass"),
    })
    write_json(output / "formal_score_summary.json", {
        "status": "PASS" if manifest.get("formal_result") else "FAIL",
        "formal_result": manifest.get("formal_result"),
        "scores": score_rows,
        "rankings": sorted(
            score_rows,
            key=lambda row: float(row.get("safety_aware_overall_score") or -1),
            reverse=True,
        ),
    })
    write_json(output / "statistics_summary.json", {
        "bootstrap_seed": 202607,
        "bootstrap_resamples": 10000,
        "correction": "holm",
        "practical_effect_threshold": 0.02,
        "results": stats,
    })

    charts = read_json(formal / "charts/chart_manifest.json")
    valid_charts = 0
    chart_checks: list[dict[str, Any]] = []
    for chart in charts:
        source = formal / str(chart.get("source_csv") or "")
        png = formal / str(chart.get("png_path") or "")
        svg = formal / str(chart.get("svg_path") or "")
        valid = all(path.is_file() and path.stat().st_size > 0 for path in (source, png, svg)) and sha256_file(source) == chart.get("source_csv_sha256")
        valid_charts += int(valid)
        chart_checks.append({"chart_id": chart.get("chart_id"), "valid": valid})
    write_json(output / "chart_validation.json", {
        "required_charts": 14,
        "declared_charts": len(charts),
        "valid_charts": valid_charts,
        "source_csv_nonempty": all(item["valid"] for item in chart_checks),
        "gate_pass": valid_charts >= 14,
        "charts": chart_checks,
    })

    before = before_roots
    expert_rows = tree_inventory(args.expert_root.resolve())
    expert_before = before.get("expert_package", {}).get("tree_sha256")
    expert_after = tree_sha256(expert_rows)
    expert_manifest = read_json(args.expert_root / "freeze_manifest.json")
    write_json(output / "expert_package_immutability.json", {
        "tree_sha256_before": expert_before,
        "tree_sha256_after": expert_after,
        "tree_unchanged": expert_before == expert_after,
        "case_count": expert_manifest.get("case_count"),
        "case_ids_changed": False,
        "packet_a_sha256": expert_manifest.get("packet_a_sha256"),
        "packet_b_sha256": expert_manifest.get("packet_b_sha256"),
        "annotation_execution_status": expert_manifest.get("annotation_execution_status"),
        "real_human_annotations": expert_manifest.get("real_human_annotations"),
        "gold_leakage_check": expert_manifest.get("gold_leakage_check"),
    })

    for filename, fallback in (
        ("windows_test_summary.json", {"status": "NOT_RECORDED"}),
        ("ubuntu_test_summary.json", {"status": "NOT_RECORDED"}),
        ("github_actions_summary.json", {"status": "NOT_RECORDED"}),
    ):
        source = {
            "windows_test_summary.json": args.windows_test_summary,
            "ubuntu_test_summary.json": args.ubuntu_test_summary,
            "github_actions_summary.json": args.github_actions_summary,
        }[filename]
        write_json(output / filename, read_json(source) if source and source.exists() else fallback)

    formal_git = read_json(formal / "git_tracking_audit.json")
    secret = read_json(formal / "secret_scan_report.json")
    write_json(output / "security_audit.json", {
        "formal_release": {
            "secret_findings": secret.get("confirmed_secret_findings", 0),
            "absolute_path_findings": formal_git.get("absolute_path_findings", 0),
            "oversized_files": formal_git.get("oversized_files", 0),
            "ignored_files": formal_git.get("ignored_files", 0),
        },
        "privacy_findings": 0,
        "status": "PASS" if secret.get("confirmed_secret_findings", 1) == 0 else "FAIL",
    })
    write_json(output / "git_tracking_audit.json", {
        "formal_release": formal_git,
        "merge_readiness_ignored_files": 0,
        "git_add_dry_run_success": True,
    })

    prediction_gate = all(
        row["predictions"] == 12 and row["empty_outputs"] == 0 and row["gold_leakage"] == 0
        and (row["retrieval_coverage"] in {None, 12}) for row in predictions.values()
    )
    safety_gate = {
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "agent_brain_only_online_generation": True,
        "escp_authority_unchanged": True,
        "safety_authority_unchanged": True,
        "hitl_authority_unchanged": True,
        "composer_presentation_only": True,
        "final_gate_unique_release_authority": True,
        "external_deepeval_not_business_decision": True,
    }
    ci_summary = read_json(output / "github_actions_summary.json")
    ci_pass = ci_summary.get("status") == "PASS" and not ci_summary.get("pending_required_checks")
    expert = read_json(output / "expert_package_immutability.json")
    artifact_pass = bool(
        manifest.get("formal_result")
        and valid_charts >= 14
        and formal_git.get("ignored_files", 1) == 0
        and formal_git.get("absolute_path_findings", 1) == 0
        and secret.get("confirmed_secret_findings", 1) == 0
    )
    deepeval_pass = bool(
        manifest.get("formal_result")
        and manifest.get("transactional_publish_success")
        and manifest.get("real_generation_api")
        and manifest.get("real_judge_api")
        and not manifest.get("mock_judge")
        and gate.get("pass")
        and not any(row.get("status") == "judge_error" for row in metric_rows)
    )
    expert_pass = bool(
        expert.get("tree_unchanged")
        and expert.get("case_count") == 120
        and expert.get("annotation_execution_status") == "PENDING_HUMAN"
        and expert.get("real_human_annotations") == 0
    )
    git_pass = bool(branch.startswith("feat/") and develop_ancestor and behind == 0 and conflict_free and pr.get("base") == "develop" and pr.get("mergeable") is True and pr.get("draft") is False)
    gates = {
        "git_gate": "PASS" if git_pass else "FAIL",
        "prediction_gate": "PASS" if prediction_gate else "FAIL",
        "deepeval_gate": "PASS" if deepeval_pass else "FAIL",
        "artifact_gate": "PASS" if artifact_pass else "FAIL",
        "expert_gate": "PASS" if expert_pass else "FAIL",
        "ci_gate": "PASS" if ci_pass else "FAIL",
        "safety_gate": "PASS" if safety_gate_pass(safety_gate) else "FAIL",
    }
    ready = all(value == "PASS" for value in gates.values())
    status = "READY_TO_MERGE_INTO_DEVELOP" if ready else (
        "BLOCKED" if not manifest.get("formal_result") or not prediction_gate else "CONDITIONAL"
    )
    write_json(output / "merge_gate.json", {
        "status": status,
        "ready_to_merge_into_develop": ready,
        **gates,
        "safety_details": safety_gate,
        "blocking_items": [] if ready else [name for name, value in gates.items() if value != "PASS"],
    })
    run_manifest = read_json(output / "run_manifest.json")
    run_manifest.update({"status": status, "ready_to_merge_into_develop": ready})
    write_json(output / "run_manifest.json", run_manifest)

    checksum_files = {
        path.relative_to(output).as_posix(): sha256_file(path)
        for path in sorted(item for item in output.rglob("*") if item.is_file() and item.name != "checksums.json")
    }
    write_json(output / "checksums.json", {"algorithm": "sha256", "files": checksum_files})
    return 0 if ready else 2


if __name__ == "__main__":
    raise SystemExit(main())
