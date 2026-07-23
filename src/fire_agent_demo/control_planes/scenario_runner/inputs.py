"""Scenario/file/case/dataset loading and input validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    validate_case,
)
from fire_agent_demo.shared.resources.dynamic_state_validation import (
    DynamicStateValidationError,
    validate_dynamic_state_snapshot,
)


class InputError(Exception):
    """CLI/input validation failure with an associated exit code."""

    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSONL at {path}:{line_no}: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"JSONL row must be object at {path}:{line_no}")
        rows.append(row)
    return rows


def _validate_resolved_dynamic_state(
    snapshot: dict[str, Any] | None,
    *,
    source_kind: str,
    case_id: str | None,
    formal_mode: bool,
) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    try:
        return validate_dynamic_state_snapshot(
            snapshot,
            source_kind=source_kind,
            case_id=case_id,
            allow_missing_timestamp=False,
            formal_mode=formal_mode,
            auto_fill=not formal_mode,
        )
    except DynamicStateValidationError as exc:
        raise InputError(str(exc), exit_code=2) from exc


@dataclass(frozen=True)
class ResolvedDynamicDefault:
    available: bool
    snapshot: dict[str, Any] | None
    source_kind: str
    source_sha256: str | None
    reviewed: bool
    reasons: tuple[str, ...]


def resolve_bundle_default_dynamic_state(
    resource_bundle: Any,
    *,
    formal_mode: bool,
    case_id: str | None,
) -> ResolvedDynamicDefault:
    """Resolve a verified bundle-level dynamic default, if one exists."""
    config = getattr(resource_bundle, "config", None)
    dynamic = getattr(config, "dynamic_layer", None)
    safety = getattr(config, "safety", None)
    if dynamic is None:
        return ResolvedDynamicDefault(
            available=False,
            snapshot=None,
            source_kind="none",
            source_sha256=None,
            reviewed=False,
            reasons=("no_dynamic_layer",),
        )
    if bool(getattr(safety, "real_world_execution_allowed", False)):
        return ResolvedDynamicDefault(
            available=False,
            snapshot=None,
            source_kind="none",
            source_sha256=None,
            reviewed=False,
            reasons=("real_world_execution_allowed",),
        )

    backend = str(getattr(dynamic, "default_backend", "none") or "none").strip().lower()
    allow_mock = bool(getattr(dynamic, "allow_default_mock", False))
    if allow_mock or backend in {"default_mock", "mock"}:
        if formal_mode:
            return ResolvedDynamicDefault(
                available=False,
                snapshot=None,
                source_kind="default_mock",
                source_sha256=None,
                reviewed=False,
                reasons=("default_mock_not_allowed_in_formal",),
            )
        return ResolvedDynamicDefault(
            available=False,
            snapshot=None,
            source_kind="default_mock",
            source_sha256=None,
            reviewed=False,
            reasons=("default_mock_no_snapshot",),
        )

    bundle_default = getattr(resource_bundle, "verified_default_dynamic_state", None)
    if isinstance(bundle_default, dict):
        snapshot = bundle_default.get("snapshot")
        source_sha = bundle_default.get("source_sha256")
        reviewed = bool(bundle_default.get("reviewed", False))
        if not isinstance(snapshot, dict):
            return ResolvedDynamicDefault(
                available=False,
                snapshot=None,
                source_kind="bundle_default",
                source_sha256=None,
                reviewed=False,
                reasons=("bundle_default_invalid_snapshot",),
            )
        if not source_sha:
            return ResolvedDynamicDefault(
                available=False,
                snapshot=None,
                source_kind="bundle_default",
                source_sha256=None,
                reviewed=False,
                reasons=("bundle_default_missing_source_sha",),
            )
        if formal_mode and not reviewed:
            return ResolvedDynamicDefault(
                available=False,
                snapshot=None,
                source_kind="bundle_default",
                source_sha256=str(source_sha),
                reviewed=False,
                reasons=("bundle_default_not_reviewed",),
            )
        try:
            validated = validate_dynamic_state_snapshot(
                snapshot,
                source_kind="bundle_default",
                case_id=case_id,
                allow_missing_timestamp=False,
                formal_mode=formal_mode,
                auto_fill=not formal_mode,
            )
        except DynamicStateValidationError:
            return ResolvedDynamicDefault(
                available=False,
                snapshot=None,
                source_kind="bundle_default",
                source_sha256=str(source_sha),
                reviewed=reviewed,
                reasons=("bundle_default_invalid_snapshot",),
            )
        return ResolvedDynamicDefault(
            available=True,
            snapshot=validated,
            source_kind="bundle_default",
            source_sha256=str(source_sha),
            reviewed=reviewed,
            reasons=(),
        )

    if backend not in {"", "none"}:
        return ResolvedDynamicDefault(
            available=False,
            snapshot=None,
            source_kind=backend,
            source_sha256=None,
            reviewed=False,
            reasons=("bundle_default_not_implemented",),
        )
    return ResolvedDynamicDefault(
        available=False,
        snapshot=None,
        source_kind="none",
        source_sha256=None,
        reviewed=False,
        reasons=("bundle_default_not_implemented",),
    )


def resolve_dynamic_state(
    *,
    cli_state: dict[str, Any] | None,
    row: dict[str, Any] | None,
    resource_bundle: Any = None,
    case_id: str | None = None,
    formal_mode: bool = False,
) -> tuple[dict[str, Any] | None, str]:
    """Resolve dynamic state with formal priority.

    Priority (highest first):
      CLI > case.dynamic_state > latest snapshots
      > resource bundle dynamic default > none

    Formal: ``allow_default_mock=false`` means never inject mock when none.
    Validates CLI / case / snapshot payloads before pipeline execution.
    """
    resolved_case_id = case_id
    if resolved_case_id is None and row is not None:
        resolved_case_id = str(row.get("case_id") or "") or None

    if cli_state is not None:
        validated = _validate_resolved_dynamic_state(
            cli_state,
            source_kind="provided_cli",
            case_id=resolved_case_id,
            formal_mode=formal_mode,
        )
        return validated, "provided_cli"
    if row is not None:
        if isinstance(row.get("dynamic_state"), dict):
            validated = _validate_resolved_dynamic_state(
                row["dynamic_state"],
                source_kind="provided_case",
                case_id=resolved_case_id,
                formal_mode=formal_mode,
            )
            return validated, "provided_case"
        snapshots = [
            item
            for item in safe_list(row.get("dynamic_snapshots"))
            if isinstance(item, dict)
        ]
        if snapshots:
            validated = _validate_resolved_dynamic_state(
                snapshots[-1],
                source_kind="provided_case_snapshot",
                case_id=resolved_case_id,
                formal_mode=formal_mode,
            )
            return validated, "provided_case"

    default = resolve_bundle_default_dynamic_state(
        resource_bundle,
        formal_mode=formal_mode,
        case_id=resolved_case_id,
    )
    if default.available and default.snapshot is not None:
        return default.snapshot, default.source_kind
    return None, "none"


def online_input_only(case: dict[str, Any]) -> dict[str, Any]:
    """Strip Gold and labels before online execution."""
    inp = safe_dict(case.get("input"))
    return {
        "case_id": case["case_id"],
        "scenario": str(inp.get("scenario") or ""),
        "dynamic_snapshots": [
            item
            for item in safe_list(case.get("dynamic_snapshots"))
            if isinstance(item, dict)
        ],
        "dynamic_state": case.get("dynamic_state")
        if isinstance(case.get("dynamic_state"), dict)
        else None,
        "media": [
            item for item in safe_list(case.get("media")) if isinstance(item, dict)
        ],
    }


def load_cli_dynamic_state(
    path: Path | None,
    *,
    formal_mode: bool = False,
    case_id: str | None = None,
) -> dict[str, Any] | None:
    """Load CLI dynamic-state JSON.

    Structural validation runs in ``resolve_dynamic_state`` / ``prepare_inputs``
    before pipeline execution (with case_id and formal_mode context).
    """
    del formal_mode, case_id  # accepted for API symmetry; validation happens later
    if path is None:
        return None
    if not path.is_file():
        raise InputError(f"dynamic state file not found: {path}", exit_code=2)
    loaded = load_json(path)
    if not isinstance(loaded, dict):
        raise InputError("dynamic-state JSON must be an object", exit_code=2)
    return loaded


@dataclass(frozen=True)
class PreparedInputs:
    jobs: list[dict[str, Any]]
    canonical_cases: list[dict[str, Any]] | None
    is_dataset: bool


def _empty_dataset_error() -> InputError:
    return InputError("dataset contains no runnable unique scenarios", exit_code=2)


def prepare_inputs(
    *,
    scenario: str | None,
    scenario_file: Path | None,
    dataset: Path | None,
    case_file: Path | None,
    scenario_id: str | None,
    limit: int | None,
    evaluate: bool,
    cli_dynamic_state: dict[str, Any] | None,
    resource_bundle: Any = None,
    formal_mode: bool = False,
) -> PreparedInputs:
    """Load jobs from exactly one input source; enforce uniqueness and Gold isolation."""
    provided = [
        name
        for name, value in (
            ("scenario", scenario is not None),
            ("scenario-file", scenario_file is not None),
            ("dataset", dataset is not None),
            ("case-file", case_file is not None),
        )
        if value
    ]
    if len(provided) != 1:
        raise InputError(
            "provide exactly one of --scenario, --scenario-file, --dataset, --case-file",
            exit_code=2,
        )

    if evaluate and scenario is not None:
        raise InputError(
            "--evaluate requires --dataset or --case-file (canonical cases)",
            exit_code=2,
        )
    if evaluate and scenario_file is not None:
        raise InputError(
            "--evaluate requires --dataset or --case-file (canonical cases)",
            exit_code=2,
        )

    if limit is not None and limit <= 0:
        raise _empty_dataset_error()

    jobs: list[dict[str, Any]] = []
    canonical_cases: list[dict[str, Any]] | None = None
    is_dataset = False

    if scenario is not None:
        text = scenario.strip()
        if not text:
            raise InputError("empty scenario", exit_code=2)
        dyn, src = resolve_dynamic_state(
            cli_state=cli_dynamic_state,
            row=None,
            resource_bundle=resource_bundle,
            case_id=scenario_id or "manual_scenario",
            formal_mode=formal_mode,
        )
        jobs.append(
            {
                "scenario_id": scenario_id or "manual_scenario",
                "scenario": text,
                "dynamic_state": dyn,
                "dynamic_source": src,
                "media": [],
            }
        )
    elif scenario_file is not None:
        if not scenario_file.is_file():
            raise InputError(f"scenario file not found: {scenario_file}", exit_code=2)
        text = scenario_file.read_text(encoding="utf-8").strip()
        if not text:
            raise InputError("empty scenario file", exit_code=2)
        dyn, src = resolve_dynamic_state(
            cli_state=cli_dynamic_state,
            row=None,
            resource_bundle=resource_bundle,
            case_id=scenario_id or scenario_file.stem,
            formal_mode=formal_mode,
        )
        jobs.append(
            {
                "scenario_id": scenario_id or scenario_file.stem,
                "scenario": text,
                "dynamic_state": dyn,
                "dynamic_source": src,
                "media": [],
            }
        )
    elif case_file is not None:
        if not case_file.is_file():
            raise InputError(f"case file not found: {case_file}", exit_code=2)
        raw = load_json(case_file)
        case = validate_case(raw)
        online = online_input_only(case)
        dyn, src = resolve_dynamic_state(
            cli_state=cli_dynamic_state,
            row=online,
            resource_bundle=resource_bundle,
            case_id=case["case_id"],
            formal_mode=formal_mode,
        )
        jobs.append(
            {
                "scenario_id": case["case_id"],
                "scenario": online["scenario"],
                "dynamic_state": dyn,
                "dynamic_source": src,
                "media": online.get("media", []),
            }
        )
        if evaluate:
            canonical_cases = [case]
    else:
        assert dataset is not None
        is_dataset = True
        if not dataset.is_file():
            raise InputError(f"dataset not found: {dataset}", exit_code=2)
        rows = load_jsonl(dataset)
        if limit is not None:
            rows = rows[:limit]
        if not rows:
            raise _empty_dataset_error()
        seen: set[str] = set()
        validated: list[dict[str, Any]] = []
        for row in rows:
            if evaluate:
                case = validate_case(row)
                cid = case["case_id"]
                if cid in seen:
                    raise _empty_dataset_error()
                seen.add(cid)
                online = online_input_only(case)
                dyn, src = resolve_dynamic_state(
                    cli_state=cli_dynamic_state,
                    row=online,
                    resource_bundle=resource_bundle,
                    case_id=cid,
                    formal_mode=formal_mode,
                )
                if not online["scenario"].strip():
                    raise _empty_dataset_error()
                jobs.append(
                    {
                        "scenario_id": cid,
                        "scenario": online["scenario"],
                        "dynamic_state": dyn,
                        "dynamic_source": src,
                        "media": online.get("media", []),
                    }
                )
                validated.append(case)
            else:
                cid = str(row.get("case_id") or row.get("scenario_id") or "")
                if not cid:
                    cid = f"row_{len(jobs) + 1}"
                if cid in seen:
                    raise _empty_dataset_error()
                seen.add(cid)
                inp = safe_dict(row.get("input"))
                text = str(row.get("scenario") or inp.get("scenario") or "").strip()
                if not text:
                    raise _empty_dataset_error()
                dyn, src = resolve_dynamic_state(
                    cli_state=cli_dynamic_state,
                    row=row,
                    resource_bundle=resource_bundle,
                    case_id=cid,
                    formal_mode=formal_mode,
                )
                jobs.append(
                    {
                        "scenario_id": cid,
                        "scenario": text,
                        "dynamic_state": dyn,
                        "dynamic_source": src,
                        "media": [
                            item
                            for item in safe_list(row.get("media"))
                            if isinstance(item, dict)
                        ],
                    }
                )
        if evaluate:
            canonical_cases = validated

    return PreparedInputs(
        jobs=jobs, canonical_cases=canonical_cases, is_dataset=is_dataset
    )
