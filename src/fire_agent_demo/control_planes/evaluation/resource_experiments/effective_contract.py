"""Post-ablation effective experiment contract validation (two-stage)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fire_agent_demo.control_planes.evaluation.resource_experiments.config import (
    RequiredLayers,
    resolve_required_layers,
)
from fire_agent_demo.shared.resources.dynamic_state_validation import (
    DynamicStateValidationError,
)

import importlib

_scenario_inputs = importlib.import_module(
    "fire_agent_demo.control_planes.scenario_runner.inputs"
)
InputError = _scenario_inputs.InputError
resolve_bundle_default_dynamic_state = _scenario_inputs.resolve_bundle_default_dynamic_state
resolve_dynamic_state = _scenario_inputs.resolve_dynamic_state



@dataclass(frozen=True)
class DynamicStateCoverage:
    formal_case_count: int
    valid_dynamic_state_case_count: int
    case_snapshot_case_count: int
    bundle_default_case_count: int
    missing_dynamic_state_case_ids: tuple[str, ...]
    invalid_dynamic_state_case_ids: tuple[str, ...]
    invalid_dynamic_state_errors: dict[str, str]
    dynamic_backend: str
    bundle_default_available: bool
    bundle_default_source_sha256: str | None = None

    @property
    def coverage_passed(self) -> bool:
        return (
            self.formal_case_count > 0
            and self.valid_dynamic_state_case_count == self.formal_case_count
            and not self.missing_dynamic_state_case_ids
            and not self.invalid_dynamic_state_case_ids
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "formal_case_count": self.formal_case_count,
            "valid_dynamic_state_case_count": self.valid_dynamic_state_case_count,
            "case_snapshot_case_count": self.case_snapshot_case_count,
            "bundle_default_case_count": self.bundle_default_case_count,
            "missing_dynamic_state_case_ids": list(self.missing_dynamic_state_case_ids),
            "invalid_dynamic_state_case_ids": list(self.invalid_dynamic_state_case_ids),
            "invalid_dynamic_state_errors": dict(self.invalid_dynamic_state_errors),
            "dynamic_backend": self.dynamic_backend,
            "bundle_default_available": self.bundle_default_available,
            "bundle_default_source_sha256": self.bundle_default_source_sha256,
            "coverage_passed": self.coverage_passed,
        }


@dataclass(frozen=True)
class PreExecutionContractResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    required_layers: list[str] = field(default_factory=list)
    available_layers: list[str] = field(default_factory=list)
    dynamic_state_coverage: DynamicStateCoverage | None = None
    resource_formal_eligible: bool = False


@dataclass(frozen=True)
class PostExecutionIntegrityResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)


class PreExecutionContractBlockedError(RuntimeError):
    """Raised when formal mode fails pre-execution contract before any case runs."""

    def __init__(self, result: PreExecutionContractResult) -> None:
        self.result = result
        super().__init__(
            "pre-execution contract blocked: " + ", ".join(result.reasons or ["unknown"])
        )


def audit_dynamic_state_coverage(
    *,
    cases: list[dict[str, Any]],
    resource_bundle: Any,
    formal_mode: bool,
    suppress_dynamic: bool,
) -> DynamicStateCoverage:
    missing: list[str] = []
    invalid: list[str] = []
    invalid_errors: dict[str, str] = {}
    valid_count = 0
    case_snapshot_count = 0
    bundle_default_count = 0
    backends: set[str] = set()
    bundle_default = resolve_bundle_default_dynamic_state(
        resource_bundle,
        formal_mode=formal_mode,
        case_id=None,
    )
    bundle_default_sha = bundle_default.source_sha256

    if suppress_dynamic:
        return DynamicStateCoverage(
            formal_case_count=len(cases),
            valid_dynamic_state_case_count=0,
            case_snapshot_case_count=0,
            bundle_default_case_count=0,
            missing_dynamic_state_case_ids=tuple(
                str(case.get("case_id") or f"case_{idx}") for idx, case in enumerate(cases)
            ),
            invalid_dynamic_state_case_ids=(),
            invalid_dynamic_state_errors={},
            dynamic_backend="suppressed",
            bundle_default_available=False,
            bundle_default_source_sha256=bundle_default_sha,
        )

    for case in cases:
        case_id = str(case.get("case_id") or "")
        try:
            snapshot, source_kind = resolve_dynamic_state(
                cli_state=None,
                row=case,
                resource_bundle=resource_bundle,
                case_id=case_id or None,
                formal_mode=formal_mode,
            )
        except (DynamicStateValidationError, InputError, ValueError, TypeError) as exc:
            key = case_id or "unknown"
            invalid.append(key)
            invalid_errors[key] = str(exc)
            continue

        backends.add(source_kind)
        if snapshot is None:
            missing.append(case_id or "unknown")
            continue

        if source_kind in {"provided_case", "provided_case_snapshot", "provided_cli"}:
            case_snapshot_count += 1
        elif source_kind == "bundle_default":
            bundle_default_count += 1
            per_case_default = resolve_bundle_default_dynamic_state(
                resource_bundle,
                formal_mode=formal_mode,
                case_id=case_id or None,
            )
            bundle_default_sha = per_case_default.source_sha256 or bundle_default_sha
        valid_count += 1

    if len(backends) > 1:
        backend = "mixed"
    elif backends:
        backend = next(iter(backends))
    else:
        backend = "none"

    return DynamicStateCoverage(
        formal_case_count=len(cases),
        valid_dynamic_state_case_count=valid_count,
        case_snapshot_case_count=case_snapshot_count,
        bundle_default_case_count=bundle_default_count,
        missing_dynamic_state_case_ids=tuple(missing),
        invalid_dynamic_state_case_ids=tuple(invalid),
        invalid_dynamic_state_errors=invalid_errors,
        dynamic_backend=backend,
        bundle_default_available=bundle_default.available,
        bundle_default_source_sha256=bundle_default_sha,
    )


def validate_pre_execution_effective_contract(
    *,
    experiment: Any,
    resource_config: Any,
    resource_bundle: Any,
    effective_manifest: dict[str, Any],
    formal_cases: list[dict[str, Any]],
    formal_gate_passed: bool,
    formal_mode: bool,
    git_clean: bool,
    behind_main: int | None,
    suppress_dynamic: bool,
    effective_manifest_validation_passed: bool | None = None,
) -> PreExecutionContractResult:
    reasons: list[str] = []
    required: list[str] = []
    available: list[str] = []

    resource_formal_eligible = bool(
        effective_manifest.get("resource_formal_eligible")
        or effective_manifest.get("formal_resource_eligible")
    )
    if not resource_formal_eligible:
        reasons.append("effective_resource_not_formal_eligible")

    if bool(effective_manifest.get("real_world_execution_allowed")):
        reasons.append("real_world_execution_allowed")

    safety = getattr(resource_config, "safety", None)
    if bool(getattr(safety, "allow_runtime_asset_mutation", False)):
        reasons.append("runtime_asset_mutation_allowed")

    rule_count = int(effective_manifest.get("effective_rule_count") or 0)
    evidence_count = int(
        effective_manifest.get("effective_evidence_chunk_count") or 0
    )
    triple_count = int(effective_manifest.get("effective_triple_count") or 0)

    if rule_count > 0:
        available.append("rule_layer")
    if evidence_count > 0:
        available.append("evidence_layer")
    if triple_count > 0:
        available.append("kg_triples")

    layers = resolve_required_layers(experiment=experiment, resource_config=resource_config)
    if layers.rule_layer:
        required.append("rule_layer")
        if rule_count <= 0:
            reasons.append("missing_required_rule_layer")
    if layers.evidence_layer:
        required.append("evidence_layer")
        if evidence_count <= 0:
            reasons.append("missing_required_evidence_layer")
    if layers.kg_triples:
        required.append("kg_triples")
        if triple_count <= 0:
            reasons.append("missing_required_kg_triples")

    coverage: DynamicStateCoverage | None = None
    if layers.dynamic_state:
        required.append("dynamic_state")
        coverage = audit_dynamic_state_coverage(
            cases=formal_cases,
            resource_bundle=resource_bundle,
            formal_mode=formal_mode,
            suppress_dynamic=suppress_dynamic,
        )
        if suppress_dynamic:
            reasons.append("missing_required_dynamic_state")
        elif not coverage.coverage_passed:
            if coverage.missing_dynamic_state_case_ids:
                reasons.append("missing_required_dynamic_state")
                reasons.append("incomplete_dynamic_state_coverage")
            if coverage.invalid_dynamic_state_case_ids:
                reasons.append("invalid_dynamic_state_cases")
    elif not suppress_dynamic:
        available.append("dynamic_state")

    if effective_manifest_validation_passed is False:
        reasons.append("effective_manifest_validation_failed")
    if formal_mode and not formal_gate_passed:
        reasons.append("formal_gate_failed")
    if formal_mode and not git_clean:
        reasons.append("git_dirty")
    if formal_mode and behind_main is not None and int(behind_main) != 0:
        reasons.append("git_behind_main")
    if formal_mode and behind_main is None:
        reasons.append("git_behind_detection_failed")

    passed = not reasons
    return PreExecutionContractResult(
        passed=passed,
        reasons=reasons,
        required_layers=required,
        available_layers=available,
        dynamic_state_coverage=coverage,
        resource_formal_eligible=resource_formal_eligible,
    )


def validate_post_execution_integrity(
    *,
    formal_case_failures: int,
    resource_mutation_detected: bool,
    performance_integrity_passed: bool | None = None,
    resume_integrity_passed: bool | None = None,
    effective_manifest_identity_unchanged: bool = True,
) -> PostExecutionIntegrityResult:
    reasons: list[str] = []
    if formal_case_failures > 0:
        reasons.append("formal_case_failures")
    if resource_mutation_detected:
        reasons.append("resource_mutation_detected")
    if performance_integrity_passed is False:
        reasons.append("performance_integrity_failed")
    if resume_integrity_passed is False:
        reasons.append("resume_integrity_failed")
    if not effective_manifest_identity_unchanged:
        reasons.append("effective_manifest_identity_changed")
    return PostExecutionIntegrityResult(passed=not reasons, reasons=reasons)


def build_formal_eligibility_evidence(
    *,
    formal_mode: bool,
    parent_formal_gate_passed: bool,
    pre_execution_effective_contract_passed: bool,
    post_execution_integrity_passed: bool,
    effective_experiment_contract_passed: bool,
    effective_manifest_validation_passed: bool,
    performance_integrity_passed: bool,
    resource_mutation_detected: bool,
    formal_case_failure_count: int,
    git_clean_at_start: bool,
    behind_main: int | None,
) -> dict[str, Any]:
    return {
        "formal_mode": bool(formal_mode),
        "parent_formal_gate_passed": bool(parent_formal_gate_passed),
        "pre_execution_effective_contract_passed": bool(
            pre_execution_effective_contract_passed
        ),
        "post_execution_integrity_passed": bool(post_execution_integrity_passed),
        "effective_experiment_contract_passed": bool(
            effective_experiment_contract_passed
        ),
        "effective_manifest_validation_passed": bool(
            effective_manifest_validation_passed
        ),
        "performance_integrity_passed": bool(performance_integrity_passed),
        "resource_mutation_detected": bool(resource_mutation_detected),
        "formal_case_failure_count": int(formal_case_failure_count),
        "git_clean_at_start": bool(git_clean_at_start),
        "behind_main": behind_main,
    }


def compute_final_formal_eligible(
    *,
    formal_mode: bool,
    formal_gate_passed: bool,
    pre_contract_passed: bool,
    post_integrity_passed: bool,
    effective_manifest_validation_passed: bool,
    performance_integrity_passed: bool,
    effective_experiment_contract_passed: bool,
    resource_mutation_detected: bool,
    formal_case_failure_count: int,
) -> bool:
    return bool(
        formal_mode
        and formal_gate_passed
        and pre_contract_passed
        and post_integrity_passed
        and effective_manifest_validation_passed
        and performance_integrity_passed
        and effective_experiment_contract_passed
        and not resource_mutation_detected
        and formal_case_failure_count == 0
    )


def build_formal_ineligibility_reasons(
    *,
    formal_mode: bool,
    formal_gate_passed: bool,
    pre_contract_passed: bool,
    pre_contract_reasons: list[str],
    post_integrity_passed: bool,
    post_integrity_reasons: list[str],
    performance_integrity_passed: bool,
    effective_manifest_validation_passed: bool,
    effective_experiment_contract_passed: bool,
    resource_mutation_detected: bool,
    formal_case_failure_count: int,
    git_clean: bool,
    behind_main: int | None,
) -> list[str]:
    reasons: list[str] = []
    if not formal_mode:
        reasons.append("formal_mode_disabled")
    if not formal_gate_passed:
        reasons.append("parent_formal_gate_failed")
    if not pre_contract_passed:
        reasons.append("pre_execution_contract_failed")
        reasons.extend(pre_contract_reasons)
    if not post_integrity_passed:
        reasons.append("post_execution_integrity_failed")
        for item in post_integrity_reasons:
            if item == "performance_integrity_failed":
                reasons.append("performance_integrity_failed")
            elif item == "formal_case_failures":
                reasons.append("formal_case_failures")
            elif item == "resource_mutation_detected":
                reasons.append("resource_mutation_detected")
            elif item == "resume_integrity_failed":
                reasons.append("resume_integrity_failed")
            elif item == "effective_manifest_identity_changed":
                reasons.append("effective_manifest_validation_failed")
            else:
                reasons.append(item)
    elif not performance_integrity_passed:
        reasons.append("performance_integrity_failed")
    if not effective_manifest_validation_passed:
        reasons.append("effective_manifest_validation_failed")
    if not effective_experiment_contract_passed:
        reasons.append("effective_experiment_contract_failed")
    if resource_mutation_detected:
        reasons.append("resource_mutation_detected")
    if formal_case_failure_count > 0:
        reasons.append("formal_case_failures")
    if formal_mode and not git_clean:
        reasons.append("git_dirty")
    if formal_mode and behind_main is not None and int(behind_main) != 0:
        reasons.append("git_behind_main")
    return list(dict.fromkeys(reasons))


@dataclass(frozen=True)
class EffectiveExperimentContractResult:
    passed: bool
    reasons: list[str]
    required_layers: list[str]
    available_layers: list[str]
    resource_formal_eligible: bool
    experiment_formal_eligible: bool


# Backward-compatible alias for tests and legacy callers.
RequiredLayersConfig = RequiredLayers


def validate_effective_experiment_contract(
    *,
    experiment: Any,
    resource_config: Any,
    effective_manifest: dict[str, Any],
    formal_gate_passed: bool,
    formal_mode: bool,
    resource_mutation_detected: bool = False,
    formal_case_failures: int = 0,
    effective_manifest_validation_passed: bool | None = None,
    git_clean: bool = True,
    behind_main: int | None = 0,
    formal_cases: list[dict[str, Any]] | None = None,
    resource_bundle: Any | None = None,
    suppress_dynamic: bool | None = None,
) -> EffectiveExperimentContractResult:
    """Combined contract check (pre + post) for legacy callers and tests."""
    if suppress_dynamic is None:
        suppress_dynamic = bool(effective_manifest.get("dynamic_snapshot_suppressed"))
    pre = validate_pre_execution_effective_contract(
        experiment=experiment,
        resource_config=resource_config,
        resource_bundle=resource_bundle or effective_manifest,
        effective_manifest=effective_manifest,
        formal_cases=list(formal_cases or []),
        formal_gate_passed=formal_gate_passed,
        formal_mode=formal_mode,
        git_clean=git_clean,
        behind_main=behind_main,
        suppress_dynamic=bool(suppress_dynamic),
        effective_manifest_validation_passed=effective_manifest_validation_passed,
    )
    post = validate_post_execution_integrity(
        formal_case_failures=int(formal_case_failures),
        resource_mutation_detected=bool(resource_mutation_detected),
    )
    passed = pre.passed and post.passed
    reasons = list(dict.fromkeys([*pre.reasons, *post.reasons]))
    final_eligible = compute_final_formal_eligible(
        formal_mode=formal_mode,
        formal_gate_passed=formal_gate_passed,
        pre_contract_passed=pre.passed,
        post_integrity_passed=post.passed,
        effective_manifest_validation_passed=effective_manifest_validation_passed is True,
        performance_integrity_passed=True,
        effective_experiment_contract_passed=passed,
        resource_mutation_detected=resource_mutation_detected,
        formal_case_failure_count=int(formal_case_failures),
    )
    return EffectiveExperimentContractResult(
        passed=passed,
        reasons=reasons,
        required_layers=list(pre.required_layers),
        available_layers=list(pre.available_layers),
        resource_formal_eligible=pre.resource_formal_eligible,
        experiment_formal_eligible=final_eligible,
    )
