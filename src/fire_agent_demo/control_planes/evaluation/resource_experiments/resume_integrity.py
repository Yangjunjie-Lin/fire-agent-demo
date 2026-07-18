"""Resume artifact integrity checks for resource experiments."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ResumeIntegrityReport:
    passed: bool
    missing_predictions: list[str]
    orphan_predictions: list[str]
    duplicate_execution_ids: list[str]
    invalid_phase_ids: list[str]


class ResumeIntegrityError(RuntimeError):
    """Raised when resume artifacts are internally inconsistent."""

    def __init__(self, report: ResumeIntegrityReport) -> None:
        self.report = report
        failures = []
        if report.missing_predictions:
            failures.append(f"missing_predictions={report.missing_predictions}")
        if report.orphan_predictions:
            failures.append(f"orphan_predictions={report.orphan_predictions}")
        if report.duplicate_execution_ids:
            failures.append(f"duplicate_execution_ids={report.duplicate_execution_ids}")
        if report.invalid_phase_ids:
            failures.append(f"invalid_phase_ids={report.invalid_phase_ids}")
        super().__init__("resume integrity failed: " + "; ".join(failures))


FORMAL_RE = re.compile(r"^formal::.+::rep_(\d+)$")


def _prediction_rows(
    predictions_by_execution_id: Mapping[str, Any] | Sequence[Mapping[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    if isinstance(predictions_by_execution_id, Mapping):
        for execution_id, value in predictions_by_execution_id.items():
            row = dict(value) if isinstance(value, Mapping) else {}
            row.setdefault("execution_id", str(execution_id))
            rows.append(row)
    else:
        rows = [
            dict(row)
            for row in predictions_by_execution_id
            if isinstance(row, Mapping)
        ]

    seen: set[str] = set()
    duplicates: list[str] = []
    by_execution: dict[str, dict[str, Any]] = {}
    for row in rows:
        execution_id = row.get("execution_id")
        if execution_id is None:
            execution_id = (row.get("run_config") or {}).get("execution_id")
        if execution_id is None:
            continue
        key = str(execution_id)
        if key in seen and key not in duplicates:
            duplicates.append(key)
        seen.add(key)
        by_execution[key] = row
    return by_execution, duplicates


def _expected_repetition(execution_id: str, *, formal_prefix: str) -> int | None:
    if not execution_id.startswith(formal_prefix):
        return None
    match = FORMAL_RE.match(execution_id)
    if match is None:
        return None
    return int(match.group(1))


def _row_repetition(row: Mapping[str, Any]) -> Any:
    if "repetition_index" in row:
        return row.get("repetition_index")
    run_config = row.get("run_config")
    if isinstance(run_config, Mapping):
        return run_config.get("repetition_index")
    return None


def validate_resume_integrity(
    *,
    completed_execution_ids: Sequence[str],
    failed_execution_ids: Sequence[str],
    execution_order: Sequence[str],
    predictions_by_execution_id: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    warmup_execution_ids: Sequence[str] | None = None,
    formal_prefix: str = "formal::",
) -> ResumeIntegrityReport:
    """Validate completed/failed IDs against persisted prediction rows."""

    completed = [str(item) for item in completed_execution_ids]
    failed = {str(item) for item in failed_execution_ids}
    ordered = [str(item) for item in execution_order]
    ordered_set = set(ordered)
    warmups = (
        {str(item) for item in warmup_execution_ids}
        if warmup_execution_ids is not None
        else {item for item in completed if not item.startswith(formal_prefix)}
    )
    predictions, duplicate_execution_ids = _prediction_rows(predictions_by_execution_id)

    missing_predictions = [
        execution_id
        for execution_id in completed
        if execution_id.startswith(formal_prefix)
        and execution_id not in warmups
        and execution_id not in failed
        and execution_id not in predictions
    ]
    orphan_predictions = [
        execution_id
        for execution_id in predictions
        if execution_id not in ordered_set
    ]

    invalid_phase_ids: list[str] = []
    for execution_id, row in predictions.items():
        if not execution_id.startswith(formal_prefix):
            continue
        expected = _expected_repetition(execution_id, formal_prefix=formal_prefix)
        if expected is None:
            invalid_phase_ids.append(execution_id)
            continue
        actual = _row_repetition(row)
        if actual is not None:
            try:
                actual_index = int(actual)
            except (TypeError, ValueError):
                invalid_phase_ids.append(execution_id)
                continue
            if actual_index != expected:
                invalid_phase_ids.append(execution_id)

    passed = not (
        missing_predictions
        or orphan_predictions
        or duplicate_execution_ids
        or invalid_phase_ids
    )
    report = ResumeIntegrityReport(
        passed=passed,
        missing_predictions=missing_predictions,
        orphan_predictions=orphan_predictions,
        duplicate_execution_ids=duplicate_execution_ids,
        invalid_phase_ids=invalid_phase_ids,
    )
    if not passed:
        raise ResumeIntegrityError(report)
    return report


def resume_integrity_to_dict(report: ResumeIntegrityReport) -> dict[str, Any]:
    """Return a JSON-serializable resume integrity report."""

    return asdict(report)

