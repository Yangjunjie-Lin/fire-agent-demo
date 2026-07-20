"""Preflight validation for a one-shot formal held-out evaluation."""

from __future__ import annotations

import os
import re
from typing import Any, Mapping


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _valid_sha(value: Any) -> bool:
    return isinstance(value, str) and SHA256_RE.fullmatch(value) is not None


def validate_formal_run_requirements(
    config: Mapping[str, Any],
    provenance: Mapping[str, Any],
    *,
    require_paid_confirmation: bool = False,
) -> dict[str, Any]:
    repetitions = config.get("repetitions") or {}
    prediction_repetitions = int(
        config.get("prediction_repetitions")
        or repetitions.get("prediction_repetitions")
        or repetitions.get("prediction_formal_minimum")
        or 0
    )
    judge_repetitions = int(
        config.get("judge_repetitions")
        or repetitions.get("judge_repetitions")
        or repetitions.get("judge_formal_minimum")
        or 0
    )
    required_hashes = (
        "preregistration_sha256", "split_sha256", "rubric_sha256",
        "prompt_sha256", "provider_catalog_sha256", "model_matrix_sha256",
    )
    missing_hashes = [name for name in required_hashes if not _valid_sha(provenance.get(name))]
    judge_configs = config.get("judges") or []
    judge_count = (
        len(judge_configs)
        if isinstance(judge_configs, list)
        else int(judge_configs.get("configured_count") or judge_configs.get("minimum_independent_configurations") or 0)
        if isinstance(judge_configs, Mapping)
        else 0
    )
    checks = {
        "prediction_repetitions": prediction_repetitions >= 3,
        "judge_repetitions": judge_repetitions >= 3,
        "independent_judges": judge_count >= 2,
        "complete_provenance": not missing_hashes,
        "preregistration_frozen": bool(provenance.get("preregistration_frozen")),
        "split_frozen": bool(provenance.get("split_frozen")),
        "rubric_frozen": bool(provenance.get("rubric_frozen")),
        "prompt_frozen": bool(provenance.get("prompt_frozen")),
        "no_dataset_leakage": int(provenance.get("gold_exposure_count") or 0) == 0 and int(provenance.get("heldout_prompt_exposure_count") or 0) == 0,
        "human_calibration_declared": provenance.get("human_calibration_status") in {"completed", "expert_review_pending"},
        "budget_approved": bool(provenance.get("budget_approved")),
    }
    if require_paid_confirmation:
        checks["paid_run_confirmed"] = os.environ.get("LIVE_API_CONFIRM_PAID_RUN", "").lower() == "true"
    return {
        "ready": all(checks.values()),
        "checks": checks,
        "missing_hashes": missing_hashes,
        "prediction_repetitions": prediction_repetitions,
        "judge_repetitions": judge_repetitions,
        "judge_configuration_count": judge_count,
        "formal_evaluation_complete": False,
    }


def assert_formal_run_ready(
    config: Mapping[str, Any],
    provenance: Mapping[str, Any],
    *,
    require_paid_confirmation: bool = False,
) -> dict[str, Any]:
    report = validate_formal_run_requirements(
        config, provenance, require_paid_confirmation=require_paid_confirmation
    )
    if not report["ready"]:
        failed = sorted(name for name, passed in report["checks"].items() if not passed)
        raise ValueError("formal run preflight failed: " + ", ".join(failed))
    return report


__all__ = ["validate_formal_run_requirements", "assert_formal_run_ready"]
