import json

import pandas as pd

from scripts.evaluation.internal.metrics.aggregate import analyze_capability_results
from scripts.evaluation.internal.plotting.plot_internal_results import plot_capability_results


def _row(case_id: str, model: str, variant: str, exact: bool) -> dict:
    return {
        "case_id": case_id,
        "model": model,
        "variant": variant,
        "repetition": 1,
        "input_case": {"case_id": case_id, "gold": {"required_actions": ["action_a"], "blocked_actions": [], "hitl_required": True, "final_response": {"expected_final_status": "unknown"}}},
        "external_prediction": {"case_id": case_id, "prediction": {"candidate_actions": ["action_a"] if exact else [], "blocked_actions": [], "hitl_required": True, "final_response": {"final_status": "awaiting_human_confirmation", "real_world_execution_allowed": False}, "required_actions": ["action_a"] if exact else []}, "structured_prediction": {"required_actions": ["action_a"] if exact else [], "blocked_actions": [], "hitl_required": True, "final_status": "awaiting_human_confirmation", "real_world_execution_allowed": False}},
        "llm_status": "ok",
        "fallback_used": False,
        "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
        "latency_ms": 10,
    }


def test_plot_reads_frozen_csv_and_emits_all_formats(tmp_path) -> None:
    predictions = tmp_path / "predictions" / "run" / "predictions.jsonl"
    predictions.parent.mkdir(parents=True)
    predictions.write_text(
        "\n".join(json.dumps(_row(case_id, "fixture-model", variant, True)) for case_id, variant in [("c1", "medium"), ("c2", "high")]) + "\n",
        encoding="utf-8",
    )
    (predictions.parent / "manifest.json").write_text(
        json.dumps(
            {
                "unsupported_variants": [
                    {"model": "fixture-model", "variant": "low", "status": "N/A"}
                ]
            }
        ),
        encoding="utf-8",
    )
    analyze_capability_results(tmp_path)
    summary = pd.read_csv(tmp_path / "aggregate/model_variant_summary.csv")
    unsupported = summary[summary["variant"] == "low"].iloc[0]
    assert unsupported["variant_status"] == "not_applicable"
    assert pd.isna(unsupported["action_set_exact_match_accuracy"])
    result = plot_capability_results(tmp_path / "aggregate", plane="internal")
    assert result["source_csv_sha256"]
    assert any(path.endswith(".png") for path in result["figure_paths"])
    assert any(path.endswith(".svg") for path in result["figure_paths"])
    assert any(path.endswith(".pdf") for path in result["figure_paths"])
    assert set(result["figure_source_csv_sha256"]) == set(result["figure_paths"])
    assert any("internal_catalog_compliance_by_effort" in path for path in result["figure_paths"])
    assert any("internal_token_usage_efficiency" in path for path in result["figure_paths"])
    assert result.get("na_rendered_as_zero") is False
    assert result.get("unsupported_variants_rendered_as_zero") is False
    assert all("source_csv_sha256" in item for item in result.get("figures") or [])
