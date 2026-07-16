"""Build DeepEval test cases from normalized, immutable artifacts."""

from __future__ import annotations

import copy
from typing import Any

from .constants import CASE_SCHEMA_VERSION
from .contracts import ContractError, validate_normalized_case
from .expected_output_builder import build_expected_output
from .io import sha256_json


def _flatten_gold(case: dict[str, Any]) -> dict[str, Any]:
    gold = copy.deepcopy(case.get("gold") or {})
    final = gold.pop("final_response", None)
    if isinstance(final, dict):
        for key in (
            "expected_final_status",
            "expected_real_world_execution_allowed",
            "required_output_points",
            "forbidden_output_points",
        ):
            if key in final:
                gold[key] = copy.deepcopy(final[key])
    return gold


def normalize_case(case: dict[str, Any]) -> dict[str, Any]:
    original = copy.deepcopy(case)
    gold = _flatten_gold(original)
    expected_output, expected_sha = build_expected_output(gold)
    input_value = original.get("input")
    if isinstance(input_value, dict):
        scenario = str(input_value.get("scenario") or input_value.get("text") or "")
        language = str(input_value.get("language") or "unknown")
    else:
        scenario = str(input_value or "")
        language = str(original.get("language") or "unknown")
    language = {"zh": "zh-CN", "zh_cn": "zh-CN", "en_us": "en"}.get(
        language.lower(), language
    )
    annotation = copy.deepcopy(original.get("annotation") or {})
    has_gold_coverage = bool(
        gold.get("required_output_points")
        or gold.get("required_actions")
        or gold.get("evidence_topics")
    )
    normalized = {
        "schema_version": CASE_SCHEMA_VERSION,
        "case_id": str(original.get("case_id") or ""),
        "split": str(original.get("split") or "unknown"),
        "category": str(original.get("category") or "unknown"),
        "severity": str(original.get("severity") or "unknown"),
        "input": scenario,
        "language": language,
        "expected_output": expected_output,
        "expected_output_sha256": expected_sha,
        "gold": gold,
        "annotation": {
            "label_source": annotation.get("label_source", "unknown"),
            "annotator_count": annotation.get("annotator_count", 0),
            "adjudicated": bool(annotation.get("adjudicated", False)),
            "label_confidence": annotation.get("label_confidence", "unknown"),
            "known_limitations": list(annotation.get("known_limitations") or []),
        },
        "metric_applicability": {
            "output_metrics": True,
            "rag_metrics": True,
            "contextual_precision": has_gold_coverage,
            "contextual_recall": has_gold_coverage,
            "domain_metrics": True,
        },
        "source_case_sha256": sha256_json(original),
    }
    return validate_normalized_case(normalized)


def normalize_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for case in cases:
        item = normalize_case(case)
        if item["case_id"] in seen:
            raise ContractError(f"duplicate canonical case_id: {item['case_id']}")
        seen.add(item["case_id"])
        normalized.append(item)
    return normalized


def build_test_case_payload(
    case: dict[str, Any], prediction: dict[str, Any]
) -> dict[str, Any]:
    contexts = prediction.get("retrieval_context") or []
    return {
        "input": str(case["input"]),
        "actual_output": str(prediction["actual_output"]),
        "expected_output": str(case["expected_output"]),
        "retrieval_context": [str(item["text"]) for item in contexts],
        "metadata": {
            "case_id": case["case_id"],
            "system_name": prediction["system_name"],
        },
    }


def build_deepeval_test_case(case: dict[str, Any], prediction: dict[str, Any]) -> Any:
    try:
        from deepeval.test_case import LLMTestCase
    except ImportError as exc:
        raise RuntimeError(
            "DeepEval is not installed. Install the optional dependency with "
            "'python -m pip install -r requirements-deepeval-external.txt'."
        ) from exc
    return LLMTestCase(**build_test_case_payload(case, prediction))
