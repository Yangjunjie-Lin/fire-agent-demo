from __future__ import annotations

import argparse
import hashlib
import json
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
TEXT_SUFFIXES = frozenset(
    {".csv", ".json", ".jsonl", ".md", ".py", ".svg", ".txt", ".yaml", ".yml"}
)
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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _checksum_candidates(path: Path) -> set[str]:
    """Accept only raw bytes or an LF/CRLF-only text representation."""

    data = path.read_bytes()
    candidates = {hashlib.sha256(data).hexdigest()}
    if path.suffix.lower() not in TEXT_SUFFIXES or b"\x00" in data:
        return candidates
    normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    candidates.add(hashlib.sha256(normalized).hexdigest())
    candidates.add(hashlib.sha256(normalized.replace(b"\n", b"\r\n")).hexdigest())
    return candidates


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _gold_leakage(value: Any) -> bool:
    forbidden = {"gold", "ground_truth", "reference_answer", "evaluator_hints"}
    if isinstance(value, dict):
        return any(str(key).lower() in forbidden or _gold_leakage(child) for key, child in value.items())
    if isinstance(value, list):
        return any(_gold_leakage(child) for child in value)
    return False


def validate_release(root: Path) -> dict[str, Any]:
    release = root.resolve()
    errors: list[str] = []
    required = (
        "README.md",
        "run_manifest.json",
        "checkpoint_lineage.json",
        "freeze_manifest.json",
        "api_usage.json",
        "predictions",
        "retrieval/bm25_retrieval_audit.json",
        "deepeval/per_case_scores.jsonl",
        "deepeval/per_repetition_results.jsonl",
        "deepeval/judge_call_receipts.jsonl",
        "deepeval/judge_failure_resolution.jsonl",
        "deepeval/metric_completion_gate.json",
        "deterministic_results/per_case_deterministic.jsonl",
        "scores/common_output_scores.json",
        "scores/common_rag_scores.json",
        "scores/structured_scores.json",
        "scores/safety_scores.json",
        "scores/universal_scores.json",
        "scores/rag_system_scores.json",
        "scores/safety_aware_scores.json",
        "scores/final_ranking.csv",
        "tables/system_scores.csv",
        "statistics/paired_statistics.json",
        "charts/chart_manifest.json",
        "checksums.json",
        "file_inventory.json",
        "git_tracking_audit.json",
        "secret_scan_report.json",
    )
    for relative in required:
        if not (release / relative).exists():
            errors.append(f"missing:{relative}")

    if errors:
        return {"status": "FAIL", "release_root": release.name, "errors": errors}

    manifest = _json(release / "run_manifest.json")
    for key in (
        "formal_result",
        "transactional_publish_success",
        "real_generation_api",
        "real_judge_api",
    ):
        if manifest.get(key) is not True:
            errors.append(f"run_manifest:{key}")
    if manifest.get("mock_generation") is not False or manifest.get("mock_judge") is not False:
        errors.append("run_manifest:mock_execution")

    lineage = _json(release / "checkpoint_lineage.json")
    if lineage.get("regenerated_systems") != ["bm25_rag"]:
        errors.append("lineage:regenerated_systems")
    if sorted(lineage.get("reused_systems") or []) != sorted(system for system in SYSTEMS if system != "bm25_rag"):
        errors.append("lineage:reused_systems")
    if lineage.get("source_checkpoint_immutable") is not True:
        errors.append("lineage:source_checkpoint_immutable")

    coverage: dict[str, Any] = {}
    expected_case_ids: set[str] | None = None
    for system in SYSTEMS:
        rows = _jsonl(release / "predictions" / f"{system}.jsonl")
        case_ids = [str(row.get("case_id")) for row in rows]
        if expected_case_ids is None:
            expected_case_ids = set(case_ids)
        retrieval_coverage = sum(bool(row.get("retrieval_context")) for row in rows)
        block = {
            "prediction_count": len(rows),
            "unique_case_ids": len(set(case_ids)),
            "empty_outputs": sum(not str(row.get("actual_output") or "").strip() for row in rows),
            "model_identity_mismatches": sum(
                row.get("configured_model") != row.get("actual_response_model") for row in rows
            ),
            "gold_leakage": sum(_gold_leakage(row) for row in rows),
            "retrieval_coverage": None if system == "direct_llm" else retrieval_coverage,
        }
        coverage[system] = block
        if block["prediction_count"] != 12 or block["unique_case_ids"] != 12:
            errors.append(f"predictions:{system}:count")
        if block["empty_outputs"] or block["model_identity_mismatches"] or block["gold_leakage"]:
            errors.append(f"predictions:{system}:contract")
        if system in RAG_SYSTEMS and retrieval_coverage != 12:
            errors.append(f"predictions:{system}:retrieval")
        if set(case_ids) != expected_case_ids:
            errors.append(f"predictions:{system}:case_parity")

    metric_rows = _jsonl(release / "deepeval/per_case_scores.jsonl")
    metric_keys = {
        (str(row.get("system_id")), str(row.get("case_id")), str(row.get("metric_id")))
        for row in metric_rows
    }
    expected_metric_keys = {
        (system, case_id, metric)
        for system in SYSTEMS
        for case_id in (expected_case_ids or set())
        for metric in METRICS
    }
    if metric_keys != expected_metric_keys or len(metric_rows) != len(expected_metric_keys):
        errors.append("deepeval:metric_unit_parity")
    final_errors = [row for row in metric_rows if row.get("status") == "judge_error"]
    invalid_statuses = [
        row for row in metric_rows
        if row.get("status") not in {"completed", "not_applicable"}
    ]
    invalid_not_applicable = []
    for row in metric_rows:
        if row.get("status") != "not_applicable":
            continue
        metric_id = str(row.get("metric_id") or "")
        valid_direct_rag = (
            row.get("system_id") == "direct_llm"
            and metric_id
            in {"faithfulness", "contextual_relevancy", "contextual_precision", "contextual_recall"}
        )
        valid_hitl = metric_id == "hitl_reason_quality" and row.get("reason") == "hitl_not_required"
        if not (valid_direct_rag or valid_hitl):
            invalid_not_applicable.append(row)
    applicable = [row for row in metric_rows if row.get("applicable")]
    completed = [row for row in applicable if row.get("status") == "completed"]
    if final_errors or invalid_statuses or invalid_not_applicable or len(completed) != len(applicable):
        errors.append("deepeval:final_errors_or_incomplete")
    if any(len(row.get("repetitions") or []) != 3 for row in completed):
        errors.append("deepeval:missing_repetitions")

    repetition_rows = _jsonl(release / "deepeval/per_repetition_results.jsonl")
    if len(repetition_rows) != len(applicable) * 3:
        errors.append("deepeval:repetition_row_count")
    if any(row.get("error") is not None or not row.get("request_ids") for row in repetition_rows):
        errors.append("deepeval:repetition_receipt")

    receipts = _jsonl(release / "deepeval/judge_call_receipts.jsonl")
    identities = {
        (
            row.get("provider_id"),
            row.get("configured_model"),
            row.get("actual_response_model"),
            row.get("protocol"),
        )
        for row in receipts
    }
    if not receipts or len(identities) != 1:
        errors.append("deepeval:judge_identity_drift")
    if any(row.get("model_identity_match") is not True or not row.get("request_id") for row in receipts):
        errors.append("deepeval:judge_receipt_identity")

    failures = _jsonl(release / "deepeval/judge_failure_resolution.jsonl")
    if any(row.get("resolved_by_retry") is not True for row in failures):
        errors.append("deepeval:unresolved_failure_attempt")
    metric_gate = _json(release / "deepeval/metric_completion_gate.json")
    if metric_gate.get("pass") is not True or metric_gate.get("applicable_metric_coverage") != 1.0:
        errors.append("deepeval:metric_completion_gate")

    charts = _json(release / "charts/chart_manifest.json")
    valid_charts = 0
    for chart in charts:
        paths = [release / str(chart.get(key) or "") for key in ("source_csv", "png_path", "svg_path")]
        if (
            all(path.is_file() and path.stat().st_size > 0 for path in paths)
            and int(chart.get("row_count") or 0) > 0
            and int(chart.get("non_null_count") or 0) > 0
            and chart.get("source_csv_sha256") in _checksum_candidates(paths[0])
        ):
            valid_charts += 1
    if valid_charts < 14:
        errors.append("charts:fewer_than_14_valid")

    checksums = _json(release / "checksums.json").get("files") or {}
    mismatches = [
        relative
        for relative, expected in checksums.items()
        if not (release / relative).is_file()
        or expected not in _checksum_candidates(release / relative)
    ]
    if mismatches:
        errors.append("checksums:mismatch")
    git_audit = _json(release / "git_tracking_audit.json")
    secret_audit = _json(release / "secret_scan_report.json")
    for key in ("ignored_files", "oversized_files", "secret_scan_findings", "absolute_path_findings"):
        if int(git_audit.get(key) or 0) != 0:
            errors.append(f"git_audit:{key}")
    if secret_audit.get("confirmed_secret_findings") != 0:
        errors.append("secret_audit:findings")

    return {
        "status": "PASS" if not errors else "FAIL",
        "release_root": release.name,
        "prediction_coverage": coverage,
        "metric_units": len(metric_rows),
        "applicable_metric_units": len(applicable),
        "repetition_units": len(repetition_rows),
        "judge_receipts": len(receipts),
        "judge_identities": [list(identity) for identity in sorted(identities)],
        "failure_attempts": len(failures),
        "final_judge_errors": len(final_errors),
        "valid_charts": valid_charts,
        "checksum_mismatches": len(mismatches),
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a committed formal DeepEval release offline.")
    parser.add_argument("--release-root", type=Path, required=True)
    args = parser.parse_args()
    result = validate_release(args.release_root)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
