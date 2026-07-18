"""Complete freeze workflow API invoked by the reproduce CLI."""

from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_ARTIFACT_MANIFEST,
    REPO_ROOT,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.result_registry import (
    build_result_registry,
    update_summary_file,
    write_result_registry,
)
from fire_agent_demo.control_planes.evaluation.freeze.deterministic_validator import (
    compare_deterministic_trees,
)
from fire_agent_demo.control_planes.evaluation.freeze.manifest_builder import build_manifest
from fire_agent_demo.control_planes.evaluation.freeze.path_context import FreezePathContext
from fire_agent_demo.control_planes.evaluation.freeze.plan import (
    DETERMINISTIC_COMPARE_PATHS,
    build_pipeline_steps,
)
from fire_agent_demo.control_planes.evaluation.freeze.preflight import (
    behind_main_count,
    changed_paths,
    git_porcelain,
    git_sha,
    load_yaml_or_json,
    run_preflight,
)
from fire_agent_demo.control_planes.evaluation.freeze.publisher import atomic_publish
from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    FreezeReceiptWriteError,
    _validate_validation_report_schema,
    build_final_receipt_validation_report_payload,
    build_receipt_validation_report_payload,
    read_bound_file,
    try_write_freeze_completion_receipt_validation_report,
    validate_freeze_completion_receipt,
    validate_freeze_receipt_evidence_bundle,
    validate_freeze_status_consistency_paths,
    write_freeze_completion_receipt,
)
from fire_agent_demo.control_planes.evaluation.freeze.required_validators import (
    core_validators_ok,
    resource_validators_ok,
)
from fire_agent_demo.control_planes.evaluation.freeze.staging import (
    run_command,
    run_pipeline,
    staging_env,
    write_awaiting_formal,
    write_json,
)
from fire_agent_demo.control_planes.evaluation.freeze.validator_runner import run_validators


@dataclass(frozen=True)
class FreezeOptions:
    """CLI-facing options for a freeze / reproduce run."""

    config: Path
    dry_run: bool = False
    allow_paid_llm: bool = False
    skip_pytest: bool = False
    skip_heavy: bool = False
    require_clean_start: bool = False
    verify_deterministic: bool = False
    preflight_only: bool = False
    model_id: str = "mock_offline"


def _status_path(run_root: Path) -> Path:
    return run_root / "freeze_run_status.json"


def _mirror_publish_fields(publish_report: dict[str, Any]) -> dict[str, Any]:
    def _mirror_bool(name: str) -> bool:
        return publish_report.get(name) is True

    return {
        "publish_attempted": _mirror_bool("publish_attempted"),
        "publish_completed": _mirror_bool("publish_completed"),
        "formal_artifacts_modified": _mirror_bool("formal_artifacts_modified"),
        "publish_status": str(publish_report.get("publish_status") or "failed"),
        "rollback_attempted": _mirror_bool("rollback_attempted"),
        "rollback_completed": _mirror_bool("rollback_completed"),
        "post_publish_validation_passed": _mirror_bool("post_publish_validation_passed"),
        "backup_cleanup_attempted": _mirror_bool("backup_cleanup_attempted"),
        "backup_cleanup_completed": _mirror_bool("backup_cleanup_completed"),
        "backup_paths_removed": _mirror_bool("backup_paths_removed"),
        "cleanup_warning": _mirror_bool("cleanup_warning"),
        "lock_acquired": _mirror_bool("lock_acquired"),
        "lock_released": _mirror_bool("lock_released"),
        "lock_release_error": publish_report.get("lock_release_error"),
        "lock_warning": _mirror_bool("lock_warning"),
        "transaction_id": str(publish_report.get("transaction_id") or ""),
    }


def _write_run_status(
    run_root: Path,
    *,
    execution_class: str,
    freeze_status: str,
    formal_artifacts_modified: bool,
    staging_used: bool,
    atomic_publish_used: bool,
    behind_main: int | None,
    source_tree_clean_at_start: bool,
    exit_code: int,
    publish_attempted: bool = False,
    publish_completed: bool = False,
    publish_status: str = "not_started",
    rollback_attempted: bool = False,
    rollback_completed: bool = False,
    post_publish_validation_passed: bool = False,
    backup_cleanup_attempted: bool = False,
    backup_cleanup_completed: bool = False,
    backup_paths_removed: bool = False,
    cleanup_warning: bool = False,
    lock_acquired: bool = False,
    lock_released: bool = False,
    lock_release_error: str | None = None,
    lock_warning: bool = False,
    freeze_completion_status: str | None = None,
    transaction_id: str | None = None,
) -> dict[str, Any]:
    payload = {
        "execution_class": execution_class,
        "freeze_status": freeze_status,
        "formal_artifacts_modified": formal_artifacts_modified,
        "staging_used": staging_used,
        "atomic_publish_used": atomic_publish_used,
        "behind_main": behind_main,
        "source_tree_clean_at_start": source_tree_clean_at_start,
        "exit_code": exit_code,
        "publish_attempted": publish_attempted,
        "publish_completed": publish_completed,
        "publish_status": publish_status,
        "rollback_attempted": rollback_attempted,
        "rollback_completed": rollback_completed,
        "post_publish_validation_passed": post_publish_validation_passed,
        "backup_cleanup_attempted": backup_cleanup_attempted,
        "backup_cleanup_completed": backup_cleanup_completed,
        "backup_paths_removed": backup_paths_removed,
        "cleanup_warning": cleanup_warning,
        "lock_acquired": lock_acquired,
        "lock_released": lock_released,
        "lock_release_error": lock_release_error,
        "lock_warning": lock_warning,
    }
    if freeze_completion_status is not None:
        payload["freeze_completion_status"] = freeze_completion_status
    if transaction_id is not None:
        payload["transaction_id"] = transaction_id
    run_root.mkdir(parents=True, exist_ok=True)
    _status_path(run_root).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return payload


def _safe_unlink_receipt(path: Path) -> tuple[bool, str | None]:
    if not path.is_file():
        return True, None
    try:
        path.unlink()
    except OSError as exc:
        return False, f"receipt deletion failed: {type(exc).__name__}: {exc}"
    return True, None


def _final_receipt_sha_flags_ok(revalidation: dict[str, Any]) -> bool:
    return all(
        revalidation.get(flag) is True
        for flag in (
            "artifact_manifest_sha_matches",
            "publish_status_sha_matches",
            "freeze_run_status_sha_matches",
            "consistency_report_sha_matches",
        )
    )


def _enrich_initial_receipt_validation_report(
    report_payload: dict[str, Any],
    *,
    execution_class: str,
    source_tree_clean_at_start: bool,
    behind_main: int | None,
) -> dict[str, Any]:
    return {
        **report_payload,
        "evidence_closure_phase": "initial",
        "execution_class": execution_class,
        "source_tree_clean_at_start": source_tree_clean_at_start,
        "behind_main": behind_main,
        "receipt_evidence_complete": False,
        "formal_receipt_evidence_complete": False,
        "formal_eligible": False,
        "errors": [],
        "validation_passed": report_payload.get("validation_passed") is True,
    }


def _run_final_receipt_revalidation(
    *,
    receipt_path: Path,
    repo_root: Path,
    run_root: Path,
    paper_manifest_path: Path,
    publish_status_path: Path,
    freeze_run_status_path: Path,
    consistency_path: Path,
    transaction_id: str,
    source_commit_sha: str,
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    final_receipt_revalidation = validate_freeze_completion_receipt(
        receipt_path=receipt_path,
        repo_root=repo_root,
        run_root=run_root,
        expected_artifact_manifest_path=paper_manifest_path,
        expected_publish_status_path=publish_status_path,
        expected_freeze_run_status_path=freeze_run_status_path,
        expected_consistency_report_path=consistency_path,
        expected_transaction_id=transaction_id,
        expected_source_commit_sha=source_commit_sha,
    )
    if not final_receipt_revalidation.get("validation_passed"):
        errors.append("receipt revalidation failed")
    elif not _final_receipt_sha_flags_ok(final_receipt_revalidation):
        errors.append("final receipt revalidation sha binding failed")
    return final_receipt_revalidation, errors


def _run_final_receipt_evidence_revalidation(
    *,
    receipt_path: Path,
    receipt_validation_path: Path,
    repo_root: Path,
    run_root: Path,
    paper_manifest_path: Path,
    publish_status_path: Path,
    freeze_run_status_path: Path,
    consistency_path: Path,
    transaction_id: str,
    source_commit_sha: str,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    errors: list[str] = []
    final_receipt_revalidation = validate_freeze_completion_receipt(
        receipt_path=receipt_path,
        repo_root=repo_root,
        run_root=run_root,
        expected_artifact_manifest_path=paper_manifest_path,
        expected_publish_status_path=publish_status_path,
        expected_freeze_run_status_path=freeze_run_status_path,
        expected_consistency_report_path=consistency_path,
        expected_transaction_id=transaction_id,
        expected_source_commit_sha=source_commit_sha,
    )
    if not final_receipt_revalidation.get("validation_passed"):
        errors.append("receipt revalidation failed")
    elif not _final_receipt_sha_flags_ok(final_receipt_revalidation):
        errors.append("final receipt revalidation sha binding failed")

    final_bundle_revalidation = validate_freeze_receipt_evidence_bundle(
        receipt_path=receipt_path,
        receipt_validation_path=receipt_validation_path,
        repo_root=repo_root,
        run_root=run_root,
        expected_artifact_manifest_path=paper_manifest_path,
        expected_publish_status_path=publish_status_path,
        expected_freeze_run_status_path=freeze_run_status_path,
        expected_consistency_report_path=consistency_path,
        expected_transaction_id=transaction_id,
        expected_source_commit_sha=source_commit_sha,
    )
    if not final_bundle_revalidation.get("evidence_bundle_valid"):
        errors.extend(final_bundle_revalidation.get("errors") or [])
        if not errors:
            errors.append("receipt evidence bundle revalidation failed")

    return final_receipt_revalidation, final_bundle_revalidation, errors


def _success_receipt_outcome(
    *,
    prior_consistency: dict[str, Any],
    enriched: dict[str, Any],
    final_receipt_revalidation: dict[str, Any],
    final_bundle_revalidation: dict[str, Any],
) -> dict[str, Any]:
    final_bundle_passed = final_bundle_revalidation.get("evidence_bundle_valid") is True
    enriched = {
        **enriched,
        "final_bundle_revalidation_passed": final_bundle_passed,
        "receipt_evidence_complete": final_bundle_revalidation.get("receipt_evidence_complete") is True,
        "formal_receipt_evidence_complete": (
            final_bundle_revalidation.get("formal_receipt_evidence_complete") is True
        ),
        "formal_eligible": final_bundle_revalidation.get("formal_eligible") is True,
    }
    return {
        **prior_consistency,
        "disk_consistency": prior_consistency,
        "receipt_validation": enriched,
        "evidence_bundle": final_bundle_revalidation,
        "final_receipt_revalidation": final_receipt_revalidation,
        "final_bundle_revalidation": final_bundle_revalidation,
    }


def _final_bundle_formal_success(final_bundle_revalidation: dict[str, Any]) -> bool:
    return (
        final_bundle_revalidation.get("evidence_bundle_valid") is True
        and final_bundle_revalidation.get("receipt_evidence_complete") is True
        and final_bundle_revalidation.get("formal_receipt_evidence_complete") is True
        and final_bundle_revalidation.get("formal_eligible") is True
    )


def _formal_ineligibility_reason(
    *,
    final_bundle_revalidation: dict[str, Any],
    behind_main: int | None,
    source_tree_clean_at_start: bool,
) -> str:
    if final_bundle_revalidation.get("evidence_bundle_valid") is not True:
        return "receipt evidence bundle validation failed"
    if final_bundle_revalidation.get("receipt_evidence_complete") is not True:
        return "receipt evidence closure incomplete"
    if final_bundle_revalidation.get("formal_receipt_evidence_complete") is not True:
        return "formal receipt evidence incomplete"
    if source_tree_clean_at_start is not True:
        return "source tree was not clean at start"
    if behind_main is None:
        return "branch sync status unknown"
    if behind_main > 0:
        return "branch is behind main"
    if final_bundle_revalidation.get("formal_eligible") is not True:
        return "final receipt evidence is not formal eligible"
    return "final receipt evidence is not formal eligible"


def _receipt_failure_errors(
    receipt_validation: dict[str, Any],
    *,
    failure_reason: str | None,
) -> list[str]:
    raw_errors = receipt_validation.get("errors")
    if isinstance(raw_errors, list):
        errors = [item for item in raw_errors if isinstance(item, str) and item.strip()]
    elif raw_errors:
        errors = [str(raw_errors)]
    else:
        errors = []
    if failure_reason and failure_reason not in errors:
        errors.append(failure_reason)
    if not errors:
        errors.append("receipt evidence validation failed")
    return errors


def _normalize_receipt_failure_validation(
    receipt_validation: dict[str, Any],
    *,
    failure_reason: str | None,
) -> dict[str, Any]:
    enriched = dict(receipt_validation)
    if "final_bundle_revalidation" in enriched:
        enriched["observed_final_bundle_revalidation"] = enriched.pop("final_bundle_revalidation")
    for field in (
        "evidence_closure_phase",
        "initial_evidence_bundle_valid",
        "final_receipt_revalidation_passed",
        "final_receipt_sha_bindings_passed",
        "final_bundle_revalidation_passed",
        "final_bundle_revalidation_required",
        "receipt_evidence_candidate_complete",
    ):
        enriched.pop(field, None)
    errors = _receipt_failure_errors(enriched, failure_reason=failure_reason)
    enriched.update(
        {
            "validation_passed": False,
            "errors": errors,
            "receipt_evidence_failure_reason": failure_reason or errors[0],
            "receipt_evidence_complete": False,
            "formal_receipt_evidence_complete": False,
            "formal_eligible": False,
        }
    )
    return enriched


def _finalize_receipt_evidence_failure(
    *,
    run_root: Path,
    paper_manifest_path: Path,
    publish_status_path: Path,
    freeze_run_status_path: Path,
    consistency_path: Path,
    receipt_path: Path,
    receipt_validation_path: Path,
    receipt_validation: dict[str, Any],
    execution_class: str,
    behind_main: int | None,
    source_tree_clean_at_start: bool,
    staging_used: bool,
    atomic_publish_used: bool,
    final_mirror: dict[str, Any],
    failure_reason: str | None = None,
) -> tuple[int, dict[str, Any]]:
    _write_run_status(
        run_root,
        execution_class=execution_class,
        freeze_status="failed_receipt_validation",
        formal_artifacts_modified=True,
        staging_used=staging_used,
        atomic_publish_used=atomic_publish_used,
        behind_main=behind_main,
        source_tree_clean_at_start=source_tree_clean_at_start,
        exit_code=4,
        publish_attempted=True,
        publish_completed=True,
        publish_status="passed",
        rollback_attempted=False,
        rollback_completed=False,
        post_publish_validation_passed=True,
        backup_cleanup_attempted=final_mirror["backup_cleanup_attempted"],
        backup_cleanup_completed=final_mirror["backup_cleanup_completed"],
        backup_paths_removed=final_mirror["backup_paths_removed"],
        cleanup_warning=False,
        lock_acquired=final_mirror["lock_acquired"],
        lock_released=True,
        lock_release_error=None,
        lock_warning=False,
        freeze_completion_status="failed_receipt_validation",
        transaction_id=final_mirror["transaction_id"],
    )
    final_consistency = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper_manifest_path,
        freeze_run_status_path=freeze_run_status_path,
        publish_status_path=publish_status_path,
        allow_provisional_pass=False,
    )

    receipt_snapshot = read_bound_file(receipt_path)
    removal_attempted = receipt_path.is_file()
    removed, removal_error = _safe_unlink_receipt(receipt_path)
    enriched: dict[str, Any] = {
        **_normalize_receipt_failure_validation(
            receipt_validation,
            failure_reason=failure_reason,
        ),
        "execution_class": execution_class,
        "source_tree_clean_at_start": source_tree_clean_at_start,
        "behind_main": behind_main,
        "invalid_receipt_removal_attempted": removal_attempted,
        "invalid_receipt_removed": removed and removal_attempted,
        "invalid_receipt_removal_error": removal_error,
    }
    if removal_error:
        existing_errors = list(enriched.get("errors") or [])
        if removal_error not in existing_errors:
            existing_errors.append(removal_error)
        enriched["errors"] = existing_errors

    report_payload = build_receipt_validation_report_payload(
        enriched,
        receipt_path=receipt_path,
        run_root=run_root,
        receipt_snapshot=receipt_snapshot,
    )
    schema_ok, schema_errors = _validate_validation_report_schema(
        report_payload,
        receipt_path=receipt_path,
        run_root=run_root,
        receipt_bytes_sha256=receipt_snapshot.sha256,
    )
    report_payload = {
        **report_payload,
        "failure_validation_report_schema_valid": schema_ok,
        "failure_validation_report_schema_errors": schema_errors,
    }
    report_written, report_error = try_write_freeze_completion_receipt_validation_report(
        receipt_validation_path,
        report_payload,
    )
    if report_error:
        report_errors = list(report_payload.get("errors") or [])
        if report_error not in report_errors:
            report_errors.append(report_error)
        report_payload = {**report_payload, "errors": report_errors}
    enriched = {
        **report_payload,
        "receipt_validation_report_written": report_written,
        "receipt_validation_report_error": report_error,
    }

    final_consistency["receipt_validation"] = enriched
    write_json(consistency_path, final_consistency)
    return 4, final_consistency


def _apply_receipt_validation_outcome(
    *,
    run_root: Path,
    repo_root: Path,
    paper_manifest_path: Path,
    publish_status_path: Path,
    freeze_run_status_path: Path,
    consistency_path: Path,
    receipt_path: Path,
    receipt_validation_path: Path,
    receipt_validation: dict[str, Any],
    publish_report: dict[str, Any],
    execution_class: str,
    source_commit_sha: str,
    behind_main: int | None,
    source_tree_clean_at_start: bool,
    staging_used: bool,
    atomic_publish_used: bool,
    final_mirror: dict[str, Any],
    prior_consistency: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    if receipt_validation.get("validation_passed"):
        report_payload = _enrich_initial_receipt_validation_report(
            build_receipt_validation_report_payload(
                receipt_validation,
                receipt_path=receipt_path,
                run_root=run_root,
            ),
            execution_class=execution_class,
            source_tree_clean_at_start=source_tree_clean_at_start,
            behind_main=behind_main,
        )
        report_written, report_error = try_write_freeze_completion_receipt_validation_report(
            receipt_validation_path,
            report_payload,
        )
        enriched: dict[str, Any] = {
            **report_payload,
            "receipt_validation_passed": True,
            "receipt_validation_report_written": report_written,
            "receipt_validation_report_error": report_error,
            "formal_receipt_evidence_complete": False,
            "formal_eligible": False,
        }
        if not report_written:
            if execution_class == "formal":
                return _finalize_receipt_evidence_failure(
                    run_root=run_root,
                    paper_manifest_path=paper_manifest_path,
                    publish_status_path=publish_status_path,
                    freeze_run_status_path=freeze_run_status_path,
                    consistency_path=consistency_path,
                    receipt_path=receipt_path,
                    receipt_validation_path=receipt_validation_path,
                    receipt_validation=enriched,
                    execution_class=execution_class,
                    behind_main=behind_main,
                    source_tree_clean_at_start=source_tree_clean_at_start,
                    staging_used=staging_used,
                    atomic_publish_used=atomic_publish_used,
                    final_mirror=final_mirror,
                    failure_reason=(
                        "receipt validation succeeded but validation report could not be persisted"
                    ),
                )
            enriched["formal_eligible"] = False
            return 0, {**prior_consistency, "receipt_validation": enriched}

        initial_bundle = validate_freeze_receipt_evidence_bundle(
            receipt_path=receipt_path,
            receipt_validation_path=receipt_validation_path,
            repo_root=repo_root,
            run_root=run_root,
            expected_artifact_manifest_path=paper_manifest_path,
            expected_publish_status_path=publish_status_path,
            expected_freeze_run_status_path=freeze_run_status_path,
            expected_consistency_report_path=consistency_path,
            expected_transaction_id=str(publish_report.get("transaction_id") or ""),
            expected_source_commit_sha=source_commit_sha,
        )
        enriched["initial_evidence_bundle"] = initial_bundle
        enriched["initial_evidence_bundle_valid"] = initial_bundle.get("evidence_bundle_valid") is True
        if not initial_bundle.get("evidence_bundle_valid"):
            failure_reason = (
                initial_bundle.get("errors") or ["receipt evidence bundle validation failed"]
            )[0]
            if execution_class == "formal":
                return _finalize_receipt_evidence_failure(
                    run_root=run_root,
                    paper_manifest_path=paper_manifest_path,
                    publish_status_path=publish_status_path,
                    freeze_run_status_path=freeze_run_status_path,
                    consistency_path=consistency_path,
                    receipt_path=receipt_path,
                    receipt_validation_path=receipt_validation_path,
                    receipt_validation={**enriched, "errors": list(initial_bundle.get("errors") or [])},
                    execution_class=execution_class,
                    behind_main=behind_main,
                    source_tree_clean_at_start=source_tree_clean_at_start,
                    staging_used=staging_used,
                    atomic_publish_used=atomic_publish_used,
                    final_mirror=final_mirror,
                    failure_reason=failure_reason,
                )
            enriched["formal_eligible"] = False
            enriched["formal_receipt_evidence_complete"] = False
            return 0, _success_receipt_outcome(
                prior_consistency=prior_consistency,
                enriched=enriched,
                final_receipt_revalidation=receipt_validation,
                final_bundle_revalidation=initial_bundle,
            )

        transaction_id = str(publish_report.get("transaction_id") or "")
        final_receipt_revalidation, receipt_errors = _run_final_receipt_revalidation(
            receipt_path=receipt_path,
            repo_root=repo_root,
            run_root=run_root,
            paper_manifest_path=paper_manifest_path,
            publish_status_path=publish_status_path,
            freeze_run_status_path=freeze_run_status_path,
            consistency_path=consistency_path,
            transaction_id=transaction_id,
            source_commit_sha=source_commit_sha,
        )
        final_receipt_sha_bindings_passed = not receipt_errors
        if receipt_errors:
            failure_reason = receipt_errors[0]
            if execution_class == "formal":
                return _finalize_receipt_evidence_failure(
                    run_root=run_root,
                    paper_manifest_path=paper_manifest_path,
                    publish_status_path=publish_status_path,
                    freeze_run_status_path=freeze_run_status_path,
                    consistency_path=consistency_path,
                    receipt_path=receipt_path,
                    receipt_validation_path=receipt_validation_path,
                    receipt_validation={**enriched, "errors": receipt_errors},
                    execution_class=execution_class,
                    behind_main=behind_main,
                    source_tree_clean_at_start=source_tree_clean_at_start,
                    staging_used=staging_used,
                    atomic_publish_used=atomic_publish_used,
                    final_mirror=final_mirror,
                    failure_reason=failure_reason,
                )
            enriched["formal_eligible"] = False
            return 0, _success_receipt_outcome(
                prior_consistency=prior_consistency,
                enriched=enriched,
                final_receipt_revalidation=final_receipt_revalidation,
                final_bundle_revalidation=initial_bundle,
            )

        final_report_payload = build_final_receipt_validation_report_payload(
            base_report=report_payload,
            receipt_validation=receipt_validation,
            final_receipt_revalidation=final_receipt_revalidation,
            execution_class=execution_class,
            source_tree_clean_at_start=source_tree_clean_at_start,
            behind_main=behind_main,
            initial_evidence_bundle_valid=True,
            final_receipt_sha_bindings_passed=final_receipt_sha_bindings_passed,
        )
        final_report_written, final_report_error = try_write_freeze_completion_receipt_validation_report(
            receipt_validation_path,
            final_report_payload,
        )
        enriched = {
            **final_report_payload,
            "receipt_validation_passed": True,
            "receipt_validation_report_written": final_report_written,
            "receipt_validation_report_error": final_report_error,
            "initial_evidence_bundle_valid": True,
            "final_receipt_sha_bindings_passed": final_receipt_sha_bindings_passed,
        }
        if not final_report_written:
            if execution_class == "formal":
                return _finalize_receipt_evidence_failure(
                    run_root=run_root,
                    paper_manifest_path=paper_manifest_path,
                    publish_status_path=publish_status_path,
                    freeze_run_status_path=freeze_run_status_path,
                    consistency_path=consistency_path,
                    receipt_path=receipt_path,
                    receipt_validation_path=receipt_validation_path,
                    receipt_validation={**enriched, "errors": [final_report_error or "final report write failed"]},
                    execution_class=execution_class,
                    behind_main=behind_main,
                    source_tree_clean_at_start=source_tree_clean_at_start,
                    staging_used=staging_used,
                    atomic_publish_used=atomic_publish_used,
                    final_mirror=final_mirror,
                    failure_reason="final receipt validation report could not be persisted",
                )
            enriched["formal_eligible"] = False
            return 0, _success_receipt_outcome(
                prior_consistency=prior_consistency,
                enriched=enriched,
                final_receipt_revalidation=final_receipt_revalidation,
                final_bundle_revalidation=initial_bundle,
            )

        final_bundle_revalidation = validate_freeze_receipt_evidence_bundle(
            receipt_path=receipt_path,
            receipt_validation_path=receipt_validation_path,
            repo_root=repo_root,
            run_root=run_root,
            expected_artifact_manifest_path=paper_manifest_path,
            expected_publish_status_path=publish_status_path,
            expected_freeze_run_status_path=freeze_run_status_path,
            expected_consistency_report_path=consistency_path,
            expected_transaction_id=transaction_id,
            expected_source_commit_sha=source_commit_sha,
        )
        if not final_bundle_revalidation.get("evidence_bundle_valid"):
            if execution_class == "formal":
                failure_errors = list(final_bundle_revalidation.get("errors") or [])
                failure_reason = (
                    failure_errors[0]
                    if failure_errors
                    else "receipt evidence bundle revalidation failed"
                )
                return _finalize_receipt_evidence_failure(
                    run_root=run_root,
                    paper_manifest_path=paper_manifest_path,
                    publish_status_path=publish_status_path,
                    freeze_run_status_path=freeze_run_status_path,
                    consistency_path=consistency_path,
                    receipt_path=receipt_path,
                    receipt_validation_path=receipt_validation_path,
                    receipt_validation={
                        **enriched,
                        "validation_passed": False,
                        "errors": failure_errors or [failure_reason],
                        "final_bundle_revalidation": final_bundle_revalidation,
                    },
                    execution_class=execution_class,
                    behind_main=behind_main,
                    source_tree_clean_at_start=source_tree_clean_at_start,
                    staging_used=staging_used,
                    atomic_publish_used=atomic_publish_used,
                    final_mirror=final_mirror,
                    failure_reason=failure_reason,
                )
            return 0, _success_receipt_outcome(
                prior_consistency=prior_consistency,
                enriched=enriched,
                final_receipt_revalidation=final_receipt_revalidation,
                final_bundle_revalidation=final_bundle_revalidation,
            )

        outcome = _success_receipt_outcome(
            prior_consistency=prior_consistency,
            enriched=enriched,
            final_receipt_revalidation=final_receipt_revalidation,
            final_bundle_revalidation=final_bundle_revalidation,
        )
        if execution_class == "formal" and not _final_bundle_formal_success(final_bundle_revalidation):
            failure_reason = _formal_ineligibility_reason(
                final_bundle_revalidation=final_bundle_revalidation,
                behind_main=behind_main,
                source_tree_clean_at_start=source_tree_clean_at_start,
            )
            return _finalize_receipt_evidence_failure(
                run_root=run_root,
                paper_manifest_path=paper_manifest_path,
                publish_status_path=publish_status_path,
                freeze_run_status_path=freeze_run_status_path,
                consistency_path=consistency_path,
                receipt_path=receipt_path,
                receipt_validation_path=receipt_validation_path,
                receipt_validation={
                    **enriched,
                    "validation_passed": False,
                    "errors": [failure_reason],
                    "final_bundle_revalidation": final_bundle_revalidation,
                },
                execution_class=execution_class,
                behind_main=behind_main,
                source_tree_clean_at_start=source_tree_clean_at_start,
                staging_used=staging_used,
                atomic_publish_used=atomic_publish_used,
                final_mirror=final_mirror,
                failure_reason=failure_reason,
            )
        return 0, outcome

    return _finalize_receipt_evidence_failure(
        run_root=run_root,
        paper_manifest_path=paper_manifest_path,
        publish_status_path=publish_status_path,
        freeze_run_status_path=freeze_run_status_path,
        consistency_path=consistency_path,
        receipt_path=receipt_path,
        receipt_validation_path=receipt_validation_path,
        receipt_validation=receipt_validation,
        execution_class=execution_class,
        behind_main=behind_main,
        source_tree_clean_at_start=source_tree_clean_at_start,
        staging_used=staging_used,
        atomic_publish_used=atomic_publish_used,
        final_mirror=final_mirror,
    )


def _finalize_serialized_freeze_publish(
    *,
    run_root: Path,
    paper_manifest_path: Path,
    publish_report: dict[str, Any],
    execution_class: str,
    source_commit_sha: str,
    behind_main: int | None,
    source_tree_clean_at_start: bool,
    staging_used: bool,
    atomic_publish_used: bool,
    freeze_status: str,
    freeze_completion_status: str,
    exit_code: int,
    require_final_pass: bool = False,
    repo_root: Path = REPO_ROOT,
) -> tuple[int, dict[str, Any]]:
    """Write publish/freeze status files and validate serialized on-disk state."""
    publish_status_path = run_root / "publish_status.json"
    freeze_run_status_path = _status_path(run_root)
    consistency_path = run_root / "freeze_status_consistency_validator.json"
    receipt_path = run_root / "freeze_completion_receipt.json"
    receipt_validation_path = run_root / "freeze_completion_receipt_validation.json"

    publish_status_path.write_text(
        json.dumps(publish_report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    mirror = _mirror_publish_fields(publish_report)
    provisional_pass = (
        freeze_status == "pending"
        and mirror["publish_status"] == "passed"
        and not mirror["cleanup_warning"]
        and not mirror["lock_warning"]
    )
    _write_run_status(
        run_root,
        execution_class=execution_class,
        freeze_status=freeze_status,
        formal_artifacts_modified=mirror["formal_artifacts_modified"],
        staging_used=staging_used,
        atomic_publish_used=atomic_publish_used,
        behind_main=behind_main,
        source_tree_clean_at_start=source_tree_clean_at_start,
        exit_code=exit_code,
        publish_attempted=mirror["publish_attempted"] or True,
        publish_completed=mirror["publish_completed"],
        publish_status=mirror["publish_status"],
        rollback_attempted=mirror["rollback_attempted"],
        rollback_completed=mirror["rollback_completed"],
        post_publish_validation_passed=mirror["post_publish_validation_passed"],
        backup_cleanup_attempted=mirror["backup_cleanup_attempted"],
        backup_cleanup_completed=mirror["backup_cleanup_completed"],
        backup_paths_removed=mirror["backup_paths_removed"],
        cleanup_warning=mirror["cleanup_warning"],
        lock_acquired=mirror["lock_acquired"],
        lock_released=mirror["lock_released"],
        lock_release_error=mirror["lock_release_error"],
        lock_warning=mirror["lock_warning"],
        freeze_completion_status=freeze_completion_status,
        transaction_id=mirror["transaction_id"],
    )

    consistency = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper_manifest_path,
        freeze_run_status_path=freeze_run_status_path,
        publish_status_path=publish_status_path,
        allow_provisional_pass=provisional_pass,
    )
    write_json(consistency_path, consistency)

    if not consistency.get("freeze_status_consistency_passed"):
        _write_run_status(
            run_root,
            execution_class=execution_class,
            freeze_status="failed_status_consistency",
            formal_artifacts_modified=bool(publish_report.get("formal_artifacts_modified")),
            staging_used=staging_used,
            atomic_publish_used=atomic_publish_used,
            behind_main=behind_main,
            source_tree_clean_at_start=source_tree_clean_at_start,
            exit_code=4,
            publish_attempted=True,
            publish_completed=bool(publish_report.get("publish_completed")),
            publish_status=str(publish_report.get("publish_status") or "failed"),
            rollback_attempted=bool(publish_report.get("rollback_attempted")),
            rollback_completed=bool(publish_report.get("rollback_completed")),
            post_publish_validation_passed=bool(
                publish_report.get("post_publish_validation_passed")
            ),
            backup_cleanup_attempted=bool(publish_report.get("backup_cleanup_attempted")),
            backup_cleanup_completed=bool(publish_report.get("backup_cleanup_completed")),
            cleanup_warning=bool(publish_report.get("cleanup_warning")),
            lock_acquired=bool(publish_report.get("lock_acquired")),
            lock_released=bool(publish_report.get("lock_released")),
            lock_release_error=publish_report.get("lock_release_error"),
            lock_warning=bool(publish_report.get("lock_warning")),
            freeze_completion_status="failed_status_consistency",
            transaction_id=str(publish_report.get("transaction_id") or ""),
        )
        return 4, consistency

    if require_final_pass:
        final_mirror = _mirror_publish_fields(publish_report)
        final_mirror.update(
            {
                "publish_completed": True,
                "formal_artifacts_modified": True,
                "publish_status": "passed",
                "rollback_attempted": False,
                "rollback_completed": False,
                "post_publish_validation_passed": True,
                "cleanup_warning": False,
                "lock_released": True,
                "lock_release_error": None,
                "lock_warning": False,
            }
        )
        _write_run_status(
            run_root,
            execution_class=execution_class,
            freeze_status="passed",
            formal_artifacts_modified=True,
            staging_used=staging_used,
            atomic_publish_used=atomic_publish_used,
            behind_main=behind_main,
            source_tree_clean_at_start=source_tree_clean_at_start,
            exit_code=0,
            publish_attempted=final_mirror["publish_attempted"] or True,
            publish_completed=True,
            publish_status="passed",
            rollback_attempted=False,
            rollback_completed=False,
            post_publish_validation_passed=True,
            backup_cleanup_attempted=final_mirror["backup_cleanup_attempted"],
            backup_cleanup_completed=final_mirror["backup_cleanup_completed"],
            backup_paths_removed=final_mirror["backup_paths_removed"],
            cleanup_warning=False,
            lock_acquired=final_mirror["lock_acquired"],
            lock_released=True,
            lock_release_error=None,
            lock_warning=False,
            freeze_completion_status="passed",
            transaction_id=final_mirror["transaction_id"],
        )
        final_consistency = validate_freeze_status_consistency_paths(
            paper_manifest_path=paper_manifest_path,
            freeze_run_status_path=freeze_run_status_path,
            publish_status_path=publish_status_path,
            allow_provisional_pass=False,
        )
        write_json(consistency_path, final_consistency)
        if not final_consistency.get("freeze_status_consistency_passed"):
            _write_run_status(
                run_root,
                execution_class=execution_class,
                freeze_status="failed_status_consistency",
                formal_artifacts_modified=True,
                staging_used=staging_used,
                atomic_publish_used=atomic_publish_used,
                behind_main=behind_main,
                source_tree_clean_at_start=source_tree_clean_at_start,
                exit_code=4,
                publish_attempted=True,
                publish_completed=True,
                publish_status="passed",
                post_publish_validation_passed=True,
                lock_acquired=bool(publish_report.get("lock_acquired")),
                lock_released=True,
                lock_warning=False,
                cleanup_warning=False,
                freeze_completion_status="failed_status_consistency",
                transaction_id=str(publish_report.get("transaction_id") or ""),
            )
            return 4, final_consistency
        receipt_validation: dict[str, Any]
        try:
            write_freeze_completion_receipt(
                receipt_path,
                transaction_id=str(publish_report.get("transaction_id") or ""),
                artifact_manifest_path=paper_manifest_path,
                publish_status_path=publish_status_path,
                freeze_run_status_path=freeze_run_status_path,
                consistency_path=consistency_path,
                freeze_status_consistency_passed=True,
                freeze_completion_status="passed",
                source_commit_sha=source_commit_sha,
                repo_root=repo_root,
                run_root=run_root,
            )
            receipt_validation = validate_freeze_completion_receipt(
                receipt_path=receipt_path,
                repo_root=repo_root,
                run_root=run_root,
                expected_artifact_manifest_path=paper_manifest_path,
                expected_publish_status_path=publish_status_path,
                expected_freeze_run_status_path=freeze_run_status_path,
                expected_consistency_report_path=consistency_path,
                expected_transaction_id=str(publish_report.get("transaction_id") or ""),
                expected_source_commit_sha=source_commit_sha,
            )
        except FreezeReceiptWriteError as exc:
            receipt_validation = {
                "validation_passed": False,
                "receipt_present": receipt_path.is_file(),
                "receipt_valid_json": False,
                "header_schema_valid": False,
                "binding_schema_valid": False,
                "schema_valid": False,
                "semantic_validation_passed": False,
                "transaction_id_matches": False,
                "source_commit_matches": False,
                "artifact_manifest_sha_matches": False,
                "publish_status_sha_matches": False,
                "freeze_run_status_sha_matches": False,
                "consistency_report_sha_matches": False,
                "errors": [f"freeze completion receipt write failed: {exc}"],
            }
        return _apply_receipt_validation_outcome(
            run_root=run_root,
            repo_root=repo_root,
            paper_manifest_path=paper_manifest_path,
            publish_status_path=publish_status_path,
            freeze_run_status_path=freeze_run_status_path,
            consistency_path=consistency_path,
            receipt_path=receipt_path,
            receipt_validation_path=receipt_validation_path,
            receipt_validation=receipt_validation,
            publish_report=publish_report,
            execution_class=execution_class,
            source_commit_sha=source_commit_sha,
            behind_main=behind_main,
            source_tree_clean_at_start=source_tree_clean_at_start,
            staging_used=staging_used,
            atomic_publish_used=atomic_publish_used,
            final_mirror=final_mirror,
            prior_consistency=final_consistency,
        )

    return exit_code, consistency


def run_freeze(options: FreezeOptions, *, repo_root: Path = REPO_ROOT) -> int:
    """Execute the full freeze workflow; return a process exit code."""
    config_path = options.config if options.config.is_absolute() else repo_root / options.config
    config = load_yaml_or_json(config_path) if config_path.exists() else {}

    dirty_before = git_porcelain(repo_root=repo_root)
    clean_at_start = len(dirty_before) == 0
    head_at_start = git_sha(repo_root=repo_root)
    behind = behind_main_count(repo_root=repo_root)
    execution_class = "formal" if options.require_clean_start else "engineering"
    staging_used = execution_class == "formal" and not options.dry_run
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_root = (
        repo_root / "outputs" / "freeze_staging" / run_id
        if execution_class == "formal"
        else repo_root / "outputs" / "freeze_engineering" / run_id
    )
    formal_freeze_allowed = behind == 0 and clean_at_start
    publish_attempted = False
    publish_completed = False
    publish_status = "not_started"
    formal_artifacts_modified = False
    rollback_attempted = False
    rollback_completed = False
    post_publish_validation_passed = False
    atomic_publish_used = False
    backup_cleanup_attempted = False
    backup_cleanup_completed = False
    cleanup_warning = False
    lock_acquired = False
    lock_released = False
    lock_release_error: str | None = None
    lock_warning = False
    freeze_completion_status: str | None = None
    publish_transaction_id: str | None = None

    def finish(
        exit_code: int,
        *,
        freeze_status: str,
        formal_artifacts_modified_override: bool | None = None,
        atomic_publish_used_override: bool | None = None,
        publish_attempted_override: bool | None = None,
        publish_completed_override: bool | None = None,
        publish_status_override: str | None = None,
        rollback_attempted_override: bool | None = None,
        rollback_completed_override: bool | None = None,
        post_publish_validation_passed_override: bool | None = None,
        backup_cleanup_attempted_override: bool | None = None,
        backup_cleanup_completed_override: bool | None = None,
        cleanup_warning_override: bool | None = None,
        lock_acquired_override: bool | None = None,
        lock_released_override: bool | None = None,
        lock_release_error_override: str | None = None,
        lock_warning_override: bool | None = None,
        freeze_completion_status_override: str | None = None,
        transaction_id_override: str | None = None,
    ) -> int:
        _write_run_status(
            run_root,
            execution_class=execution_class,
            freeze_status=freeze_status,
            formal_artifacts_modified=(
                formal_artifacts_modified
                if formal_artifacts_modified_override is None
                else formal_artifacts_modified_override
            ),
            staging_used=staging_used,
            atomic_publish_used=(
                atomic_publish_used
                if atomic_publish_used_override is None
                else atomic_publish_used_override
            ),
            behind_main=behind,
            source_tree_clean_at_start=clean_at_start,
            exit_code=exit_code,
            publish_attempted=(
                publish_attempted
                if publish_attempted_override is None
                else publish_attempted_override
            ),
            publish_completed=(
                publish_completed
                if publish_completed_override is None
                else publish_completed_override
            ),
            publish_status=(
                publish_status
                if publish_status_override is None
                else publish_status_override
            ),
            rollback_attempted=(
                rollback_attempted
                if rollback_attempted_override is None
                else rollback_attempted_override
            ),
            rollback_completed=(
                rollback_completed
                if rollback_completed_override is None
                else rollback_completed_override
            ),
            post_publish_validation_passed=(
                post_publish_validation_passed
                if post_publish_validation_passed_override is None
                else post_publish_validation_passed_override
            ),
            backup_cleanup_attempted=(
                backup_cleanup_attempted
                if backup_cleanup_attempted_override is None
                else backup_cleanup_attempted_override
            ),
            backup_cleanup_completed=(
                backup_cleanup_completed
                if backup_cleanup_completed_override is None
                else backup_cleanup_completed_override
            ),
            cleanup_warning=(
                cleanup_warning
                if cleanup_warning_override is None
                else cleanup_warning_override
            ),
            lock_acquired=(
                lock_acquired
                if lock_acquired_override is None
                else lock_acquired_override
            ),
            lock_released=(
                lock_released
                if lock_released_override is None
                else lock_released_override
            ),
            lock_release_error=(
                lock_release_error
                if lock_release_error_override is None
                else lock_release_error_override
            ),
            lock_warning=(
                lock_warning
                if lock_warning_override is None
                else lock_warning_override
            ),
            freeze_completion_status=(
                freeze_completion_status
                if freeze_completion_status_override is None
                else freeze_completion_status_override
            ),
            transaction_id=(
                publish_transaction_id
                if transaction_id_override is None
                else transaction_id_override
            ),
        )
        return exit_code

    if options.require_clean_start and not clean_at_start and not options.preflight_only:
        print("ERROR: source tree not clean at start", file=sys.stderr)
        for line in dirty_before:
            print(line, file=sys.stderr)
        print("Refusing to write freeze_status=passed or overwrite formal manifests.", file=sys.stderr)
        return finish(2, freeze_status="failed")

    if options.require_clean_start and behind is None and not options.preflight_only:
        print(
            json.dumps(
                {
                    "preflight": "blocked",
                    "reason": "branch_sync_status_unknown",
                    "behind_main": behind,
                    "formal_freeze_allowed": False,
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return finish(2, freeze_status="failed")

    if (
        options.require_clean_start
        and behind is not None
        and behind > 0
        and not options.preflight_only
    ):
        print(
            json.dumps(
                {
                    "preflight": "blocked",
                    "reason": "branch_behind_main",
                    "behind_main": behind,
                    "formal_freeze_allowed": False,
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return finish(2, freeze_status="failed")

    preflight_errors = run_preflight(config_path, repo_root=repo_root)
    if preflight_errors:
        for err in preflight_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return finish(2, freeze_status="failed")

    if options.preflight_only:
        behind_detection_failed = behind is None
        branch_behind = behind is not None and behind > 0
        dirty_blocked = options.require_clean_start and not clean_at_start
        blocked = (
            branch_behind
            or (behind_detection_failed and options.require_clean_start)
            or dirty_blocked
        )
        reason = (
            "branch_behind_main"
            if branch_behind
            else "branch_sync_status_unknown"
            if behind_detection_failed and options.require_clean_start
            else "source_tree_dirty"
            if dirty_blocked
            else None
        )
        reasons = []
        if branch_behind:
            reasons.append("branch_behind_main")
        if behind_detection_failed and options.require_clean_start:
            reasons.append("branch_sync_status_unknown")
        if dirty_blocked:
            reasons.append("source_tree_dirty")
        payload = {
            "preflight": "blocked" if blocked else "passed",
            "source_tree_clean_at_start": clean_at_start,
            "source_commit_sha": head_at_start,
            "dirty_paths_before_run": changed_paths(dirty_before),
            "behind_main": behind,
            "formal_freeze_allowed": False if (branch_behind or behind_detection_failed) else formal_freeze_allowed,
            "canonical_scenario_entrypoint": "scripts/run_scenario.py",
            "reason": reason,
            "reasons": reasons,
        }
        if branch_behind:
            payload["preflight"] = "blocked"
            payload["reason"] = "branch_behind_main"
            payload["formal_freeze_allowed"] = False
        print(json.dumps(payload, indent=2))
        # Formal freeze blocked when behind + require-clean-start; engineering may still proceed.
        if blocked and options.require_clean_start:
            return finish(2, freeze_status="failed")
        exit_code = 0 if (clean_at_start or not options.require_clean_start) else 2
        return finish(exit_code, freeze_status="passed" if exit_code == 0 else "failed")

    if options.allow_paid_llm:
        print(
            "NOTE: --allow-paid-llm acknowledged, but this entrypoint does not "
            "auto-execute paid LLM calls. Run real API experiments manually."
        )

    # Formal freeze uses publish staging. Engineering freeze uses an isolated
    # engineering root with the same path contract but never publishes.
    junit_path = run_root / "outputs/fireagent_bench_v1/pytest_results.xml"
    test_status_report = (
        run_root
        / "artifacts"
        / "fireagent_bench_v1"
        / "paper"
        / "reports"
        / "test_status.md"
    )
    freeze_failed_step: str | None = None
    deterministic_report: dict[str, Any] | None = None
    primary_root: Path | None = None
    interop_runner = Path("artifacts/firebench_interop_v1/runner_seed_curated")
    interop_eval = Path("artifacts/firebench_interop_v1/evaluator_seed_curated")
    awaiting_path = repo_root / "outputs/interop/test_public/formal/awaiting_real_model_predictions.json"
    pytest_cmd: list[str] | None = None

    if options.verify_deterministic and not options.dry_run:
        # Dual full staging pipelines: run_a (= run_id) and run_b (= run_id_rerun).
        run_a = run_root
        run_b = (
            repo_root / "outputs" / "freeze_staging" / f"{run_id}_rerun"
            if execution_class == "formal"
            else run_root / "rerun"
        )
        run_a.mkdir(parents=True, exist_ok=True)
        run_b.mkdir(parents=True, exist_ok=True)
        primary_root = run_a

        steps_a, interop_runner, interop_eval, awaiting_path = build_pipeline_steps(
            staging_root=run_a,
            skip_heavy=options.skip_heavy,
            model_id=options.model_id,
            include_pytest=not options.skip_pytest,
            junit_path=junit_path,
        )
        if not options.skip_pytest:
            pytest_cmd = steps_a[-1]
        env_a = staging_env(run_a)
        code_a, failed_a = run_pipeline(
            steps_a,
            dry_run=False,
            env=env_a,
            staging_root=run_a,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code_a != 0:
            freeze_failed_step = failed_a
            return finish(3, freeze_status="failed")

        write_awaiting_formal(awaiting_path)

        steps_b, _runner_b, _eval_b, awaiting_b = build_pipeline_steps(
            staging_root=run_b,
            skip_heavy=options.skip_heavy,
            model_id=options.model_id,
            include_pytest=False,  # pytest once on run_a; second round is artifact regen
            junit_path=None,
        )
        env_b = staging_env(run_b)
        code_b, failed_b = run_pipeline(
            steps_b,
            dry_run=False,
            env=env_b,
            staging_root=run_b,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code_b != 0:
            # Second-round failure => deterministic failed; do not publish.
            deterministic_report = {
                "deterministic_regeneration_passed": False,
                "compared_file_count": 0,
                "mismatches": [],
                "second_round_failed_step": failed_b,
                "second_round_return_code": code_b,
            }
            det_path = run_a / "validators" / "deterministic_validator.json"
            write_json(det_path, deterministic_report)
            (run_a / "deterministic_report.json").write_text(
                json.dumps(deterministic_report, indent=2) + "\n", encoding="utf-8"
            )
            print(
                "ERROR: second staging pipeline failed; "
                "deterministic_regeneration_passed=false; freeze_status=failed",
                file=sys.stderr,
            )
            freeze_failed_step = failed_b
            # Fall through to write failed manifest without publishing.
        else:
            write_awaiting_formal(awaiting_b)
            deterministic_report = compare_deterministic_trees(
                run_a,
                run_b,
                DETERMINISTIC_COMPARE_PATHS,
            )
            det_path = run_a / "validators" / "deterministic_validator.json"
            write_json(det_path, deterministic_report)
            (run_a / "deterministic_report.json").write_text(
                json.dumps(deterministic_report, indent=2) + "\n", encoding="utf-8"
            )
            if not deterministic_report.get("deterministic_regeneration_passed"):
                print("ERROR: deterministic regeneration mismatch", file=sys.stderr)
                print(json.dumps(deterministic_report, indent=2), file=sys.stderr)

    else:
        primary_root = run_root
        primary_root.mkdir(parents=True, exist_ok=True)
        steps, interop_runner, interop_eval, awaiting_path = build_pipeline_steps(
            staging_root=primary_root,
            skip_heavy=options.skip_heavy,
            model_id=options.model_id,
            include_pytest=not options.skip_pytest,
            junit_path=junit_path,
        )
        if not options.skip_pytest:
            pytest_cmd = steps[-1]
        code, failed = run_pipeline(
            steps,
            dry_run=options.dry_run,
            env=staging_env(primary_root),
            staging_root=primary_root,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code != 0:
            freeze_failed_step = failed
            return finish(3, freeze_status="failed")
        if not options.dry_run:
            write_awaiting_formal(awaiting_path)
    if not options.dry_run and primary_root is None:
        # Staging runs already wrote registry under the staging root; avoid
        # overwriting formal outputs before validators / transactional publish.
        write_result_registry()
        update_summary_file(build_result_registry())

    dirty_after = [] if options.dry_run else git_porcelain(repo_root=repo_root)
    pytest_result: dict[str, Any] | None = None
    if not options.dry_run and pytest_cmd and junit_path.is_file():
        run_command(
            [
                sys.executable,
                "scripts/evaluation/fireagent_bench/write_test_status.py",
                "--junitxml",
                str(junit_path),
                "--output",
                str(test_status_report),
                "--clean-at-start",
                "--artifact-result",
                "passed" if freeze_failed_step is None else "failed",
                "--command",
                *pytest_cmd,
            ],
            dry_run=False,
            repo_root=repo_root,
        )
        pytest_result = {"junitxml": str(junit_path), "command": " ".join(pytest_cmd)}

    validator_dir = (
        primary_root / "validators"
        if primary_root is not None
        else repo_root / "outputs/fireagent_bench_v1/validators"
    )
    path_ctx = FreezePathContext.resolve(
        primary_root=primary_root,
        repo_root=repo_root,
    )
    # Formal resource paper claims are not frozen yet unless config opts in.
    resource_experiment_required = bool(
        config.get("resource_experiment_required", False)
    )
    head_errors: list[str] = []
    validator_results: dict[str, Any]
    if not options.dry_run:
        registry_path = path_ctx.registry_path
        if not registry_path.is_file() and not path_ctx.staging:
            registry_path = repo_root / "outputs/fireagent_bench_v1/result_registry.json"
        interop_root = path_ctx.interop_dir
        # Ensure formal tree only has awaiting status (never mock-as-formal).
        if primary_root is not None:
            formal_dir = path_ctx.interop_dir / "test_public" / "formal"
            formal_dir.mkdir(parents=True, exist_ok=True)
            awaiting_path = formal_dir / "awaiting_real_model_predictions.json"
            if not awaiting_path.is_file():
                write_awaiting_formal(awaiting_path)

        # Staging interop bundles live under the staging root when present.
        resolved_runner = (
            interop_runner
            if interop_runner.is_absolute()
            else (
                primary_root / interop_runner
                if primary_root is not None
                else repo_root / interop_runner
            )
        )
        resolved_eval = (
            interop_eval
            if interop_eval.is_absolute()
            else (
                primary_root / interop_eval
                if primary_root is not None
                else repo_root / interop_eval
            )
        )

        validator_results, head_errors = run_validators(
            validator_dir=validator_dir,
            head_at_start=head_at_start,
            interop_runner=resolved_runner,
            interop_eval=resolved_eval,
            interop_root=interop_root,
            registry_path=registry_path,
            summary_path=path_ctx.summary_path,
            paper_path=path_ctx.paper_path,
            deterministic_report=deterministic_report,
            repo_root=repo_root,
            resource_run_dir=path_ctx.resource_run_dir,
            path_context=path_ctx,
        )
    else:
        validator_results = {
            "head_consistency_passed": False,
            "interop_runner_leakage_scan_passed": False,
            "mock_formal_isolation_passed": False,
            "all_reports_synced": False,
            "all_checksums_valid": False,
            "deterministic_regeneration_passed": None,
            "resource_manifest_validation_passed": None,
            "runtime_config_validation_passed": None,
            "experiment_manifest_validation_passed": None,
            "performance_integrity_passed": None,
        }

    manifest = build_manifest(
        config,
        config_path,
        clean_at_start=clean_at_start,
        dirty_before=dirty_before,
        dirty_after=dirty_after,
        pytest_result=pytest_result,
        repo_root=repo_root,
    )
    det_ok = validator_results.get("deterministic_regeneration_passed")
    passed = (
        freeze_failed_step is None
        and not head_errors
        and not manifest["unexpected_changed_paths"]
        and (det_ok is None or det_ok is True)
        and (clean_at_start if options.require_clean_start else True)
        and core_validators_ok(validator_results)
        and resource_validators_ok(
            validator_results,
            resource_experiment_required=resource_experiment_required,
        )
    )
    # Second-round / deterministic failure forces freeze_status=failed.
    if det_ok is False:
        passed = False

    manifest["artifact_validation_status"] = "passed" if passed else "failed"
    manifest["freeze_status"] = "pending" if passed else "failed"
    manifest["freeze_completion_status"] = "pending" if passed else "failed"
    manifest["publish_status"] = "not_started"
    manifest["execution_class"] = execution_class
    manifest["resource_experiment_required"] = resource_experiment_required
    manifest["deterministic_regeneration_passed"] = validator_results.get(
        "deterministic_regeneration_passed"
    )
    manifest["deterministic_report"] = deterministic_report
    manifest["interop_runner_leakage_scan_passed"] = validator_results.get(
        "interop_runner_leakage_scan_passed"
    )
    manifest["mock_formal_isolation_passed"] = validator_results.get(
        "mock_formal_isolation_passed"
    )
    manifest["all_checksums_valid"] = validator_results.get("all_checksums_valid")
    manifest["all_reports_synced"] = validator_results.get("all_reports_synced")
    manifest["head_consistency_passed"] = validator_results.get("head_consistency_passed")
    manifest["resource_manifest_validation_passed"] = validator_results.get(
        "resource_manifest_validation_passed"
    )
    manifest["runtime_config_validation_passed"] = validator_results.get(
        "runtime_config_validation_passed"
    )
    manifest["experiment_manifest_validation_passed"] = validator_results.get(
        "experiment_manifest_validation_passed"
    )
    manifest["performance_integrity_passed"] = validator_results.get(
        "performance_integrity_passed"
    )
    manifest["validator_evidence_dir"] = str(validator_dir).replace("\\", "/")
    manifest["canonical_scenario_entrypoint"] = "scripts/run_scenario.py"
    manifest["formal_eligible"] = False
    manifest["paper_ready"] = False
    manifest["formal_freeze_allowed"] = formal_freeze_allowed and behind == 0
    manifest["head_consistency_errors"] = head_errors
    manifest["remaining_blockers"] = [
        "expert annotation",
        "private test",
        "external baseline",
        "real model experiments",
        "formal statistical comparison",
    ]
    if head_errors:
        print("ERROR: HEAD consistency failed:", head_errors, file=sys.stderr)

    if not options.dry_run:
        if not passed:
            # Never write formal PAPER_ARTIFACT_MANIFEST on failure.
            fail_root = primary_root or (repo_root / "outputs" / "freeze_staging" / run_id)
            fail_root.mkdir(parents=True, exist_ok=True)
            fail_manifest = fail_root / "paper_artifact_manifest.failed.json"
            fail_manifest.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                f"freeze failed; formal artifacts not overwritten; see {fail_manifest}",
                file=sys.stderr,
            )
            return finish(4 if det_ok is False else 3, freeze_status="failed")

        # Success: write isolated-root manifest first; formal path only via publish.
        if primary_root is not None:
            staging_manifest = path_ctx.paper_artifact_manifest
            staging_manifest.parent.mkdir(parents=True, exist_ok=True)
            staging_manifest.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"wrote isolated manifest {staging_manifest}")
            if execution_class == "formal":
                publish_attempted = True
                atomic_publish_used = True
                publish_transaction_id = uuid.uuid4().hex
                manifest["publish_transaction_id"] = publish_transaction_id
                manifest["transaction_id"] = publish_transaction_id
                staging_manifest.write_text(
                    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                fail_manifest = path_ctx.paper_artifact_manifest_failed
                paper_manifest_path = PAPER_ARTIFACT_MANIFEST
                try:
                    publish_report = atomic_publish(
                        primary_root,
                        repo_root=repo_root,
                        source_commit_sha=head_at_start,
                        transaction_id=publish_transaction_id,
                    )
                except Exception as exc:
                    print(f"ERROR: transactional publish failed: {exc}", file=sys.stderr)
                    fail_manifest.write_text(
                        json.dumps(manifest, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
                        build_publish_report,
                    )

                    publish_report = build_publish_report(
                        transaction_id=publish_transaction_id,
                        publish_status="rollback_failed",
                        error=(
                            "unexpected publish exception; transaction stage unknown: "
                            f"{exc}"
                        ),
                    )
                    exit_code, _consistency = _finalize_serialized_freeze_publish(
                        run_root=run_root,
                        paper_manifest_path=path_ctx.paper_artifact_manifest,
                        publish_report=publish_report,
                        execution_class=execution_class,
                        source_commit_sha=head_at_start,
                        behind_main=behind,
                        source_tree_clean_at_start=clean_at_start,
                        staging_used=staging_used,
                        atomic_publish_used=atomic_publish_used,
                        freeze_status="rollback_failed",
                        freeze_completion_status="rollback_failed",
                        exit_code=4,
                    )
                    return exit_code

                publish_status = str(publish_report.get("publish_status") or "failed")
                publish_completed = bool(publish_report.get("publish_completed"))
                formal_artifacts_modified = bool(
                    publish_report.get("formal_artifacts_modified")
                )
                rollback_attempted = bool(publish_report.get("rollback_attempted"))
                rollback_completed = bool(publish_report.get("rollback_completed"))
                post_publish_validation_passed = bool(
                    publish_report.get("post_publish_validation_passed")
                )
                backup_cleanup_attempted = bool(
                    publish_report.get("backup_cleanup_attempted")
                )
                backup_cleanup_completed = bool(
                    publish_report.get("backup_cleanup_completed")
                )
                cleanup_warning = bool(publish_report.get("cleanup_warning"))
                lock_acquired = bool(publish_report.get("lock_acquired"))
                lock_released = bool(publish_report.get("lock_released"))
                lock_release_error = publish_report.get("lock_release_error")
                lock_warning = bool(publish_report.get("lock_warning"))

                if publish_status == "passed_with_cleanup_warning":
                    print(
                        f"ERROR: publish succeeded but backup cleanup failed: {publish_report}",
                        file=sys.stderr,
                    )
                    fail_manifest.write_text(
                        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    exit_code, _consistency = _finalize_serialized_freeze_publish(
                        run_root=run_root,
                        paper_manifest_path=paper_manifest_path,
                        publish_report=publish_report,
                        execution_class=execution_class,
                        source_commit_sha=head_at_start,
                        behind_main=behind,
                        source_tree_clean_at_start=clean_at_start,
                        staging_used=staging_used,
                        atomic_publish_used=atomic_publish_used,
                        freeze_status="failed_cleanup",
                        freeze_completion_status="failed_cleanup",
                        exit_code=4,
                    )
                    return exit_code

                if publish_status in {
                    "passed_with_lock_warning",
                    "passed_with_post_commit_warning",
                }:
                    print(
                        f"ERROR: publish succeeded but lock release failed: {publish_report}",
                        file=sys.stderr,
                    )
                    fail_manifest.write_text(
                        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    warning_freeze_status = (
                        "failed_post_commit_cleanup"
                        if publish_status == "passed_with_post_commit_warning"
                        else "failed_lock_cleanup"
                    )
                    exit_code, _consistency = _finalize_serialized_freeze_publish(
                        run_root=run_root,
                        paper_manifest_path=paper_manifest_path,
                        publish_report=publish_report,
                        execution_class=execution_class,
                        source_commit_sha=head_at_start,
                        behind_main=behind,
                        source_tree_clean_at_start=clean_at_start,
                        staging_used=staging_used,
                        atomic_publish_used=atomic_publish_used,
                        freeze_status=warning_freeze_status,
                        freeze_completion_status=warning_freeze_status,
                        exit_code=4,
                    )
                    return exit_code

                if publish_status != "passed":
                    print(
                        f"ERROR: transactional publish failed: {publish_report}",
                        file=sys.stderr,
                    )
                    fail_manifest.write_text(
                        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    failed_status = (
                        "rollback_failed"
                        if publish_status == "rollback_failed"
                        else "failed"
                    )
                    exit_code, _consistency = _finalize_serialized_freeze_publish(
                        run_root=run_root,
                        paper_manifest_path=paper_manifest_path,
                        publish_report=publish_report,
                        execution_class=execution_class,
                        source_commit_sha=head_at_start,
                        behind_main=behind,
                        source_tree_clean_at_start=clean_at_start,
                        staging_used=staging_used,
                        atomic_publish_used=atomic_publish_used,
                        freeze_status=failed_status,
                        freeze_completion_status=failed_status,
                        exit_code=4,
                    )
                    return exit_code

                print(f"publish_status={publish_status}")
                print(f"formal manifest published to {PAPER_ARTIFACT_MANIFEST}")
                exit_code, consistency = _finalize_serialized_freeze_publish(
                    run_root=run_root,
                    paper_manifest_path=paper_manifest_path,
                    publish_report=publish_report,
                    execution_class=execution_class,
                    source_commit_sha=head_at_start,
                    behind_main=behind,
                    source_tree_clean_at_start=clean_at_start,
                    staging_used=staging_used,
                    atomic_publish_used=atomic_publish_used,
                    freeze_status="pending",
                    freeze_completion_status="pending",
                    exit_code=0,
                    require_final_pass=True,
                )
                if exit_code != 0:
                    print(
                        f"ERROR: freeze completion gate failed: {consistency}",
                        file=sys.stderr,
                    )
                    fail_manifest.write_text(
                        json.dumps(manifest, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                return exit_code
        else:
            # This branch is retained for defensive completeness; current runs
            # always use an isolated engineering or formal staging root.
            print(json.dumps(manifest, ensure_ascii=False, indent=2))
        if manifest["unexpected_changed_paths"]:
            print(
                "ERROR: unexpected non-artifact paths changed:",
                manifest["unexpected_changed_paths"],
                file=sys.stderr,
            )
            return finish(3, freeze_status="failed")
    else:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    exit_code = 0 if passed else 3
    return finish(exit_code, freeze_status="passed" if exit_code == 0 else "failed")
