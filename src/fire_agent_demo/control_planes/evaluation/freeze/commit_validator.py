"""Validate that freeze-bound commit SHAs all match the expected HEAD."""

from __future__ import annotations

from typing import Any


def validate_head_consistency(
    *,
    expected: str,
    observed: dict[str, str | None] | None = None,
    **named_shas: str | None,
) -> dict[str, Any]:
    """Assert every provided SHA equals ``expected``.

    Accepts either an ``observed`` mapping or keyword SHA fields such as
    ``paper_manifest``, ``result_registry``, ``test_status``, ``runner_manifest``,
    ``evaluator_manifest``, ``method_run_manifest``.
    """
    collected: dict[str, str | None] = {}
    if observed:
        collected.update(observed)
    collected.update(named_shas)

    errors: list[str] = []
    if not expected or expected == "unknown":
        errors.append(f"invalid expected HEAD: {expected!r}")

    for name, sha in collected.items():
        if sha is None:
            errors.append(f"missing commit sha: {name}")
            continue
        if sha != expected:
            errors.append(f"commit mismatch: {name}={sha} != expected={expected}")

    return {
        "head_consistency_passed": not errors,
        "errors": errors,
        "expected": expected,
        "observed": {key: value for key, value in collected.items()},
    }


def assert_same_source_commit(
    *shas: str | None,
    expected: str,
    names: list[str] | None = None,
) -> dict[str, Any]:
    """Compatibility helper mirroring reproduce_paper_artifacts semantics."""
    observed: dict[str, str | None] = {}
    for index, sha in enumerate(shas):
        label = names[index] if names and index < len(names) else f"sha_{index}"
        if sha is None:
            continue
        observed[label] = sha
    return validate_head_consistency(expected=expected, observed=observed)
