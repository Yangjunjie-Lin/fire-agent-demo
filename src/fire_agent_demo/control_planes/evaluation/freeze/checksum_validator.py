"""Validate artifact file checksums against manifest / registry references."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def try_sha256_file(path: Path) -> tuple[str | None, str | None]:
    """Return ``(digest, error)`` without raising for missing or unreadable files."""
    try:
        digest = sha256_file(path)
    except OSError as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if digest is None:
        return None, "file missing"
    return digest, None


def _normalize_expected(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text.startswith("sha256:"):
        text = text[len("sha256:") :]
    return text or None


def _check_pair(
    *,
    label: str,
    path: Path,
    expected: Any,
    errors: list[str],
    checked: list[dict[str, Any]],
) -> None:
    expected_digest = _normalize_expected(expected)
    actual = sha256_file(path)
    entry: dict[str, Any] = {
        "label": label,
        "path": str(path).replace("\\", "/"),
        "expected": expected_digest,
        "actual": actual,
        "ok": False,
    }
    if expected_digest is None:
        errors.append(f"missing expected checksum for {label}")
        checked.append(entry)
        return
    if actual is None:
        errors.append(f"missing file for checksum check: {label} ({path})")
        checked.append(entry)
        return
    if actual.lower() != expected_digest:
        errors.append(f"checksum mismatch: {label} expected={expected_digest} actual={actual}")
        checked.append(entry)
        return
    entry["ok"] = True
    checked.append(entry)


def validate_manifest_checksums(
    bundle_dir: Path,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate ``manifest.checksums`` entries relative to ``bundle_dir``."""
    errors: list[str] = []
    checked: list[dict[str, Any]] = []
    if manifest is None:
        manifest_path = bundle_dir / "manifest.json"
        if not manifest_path.is_file():
            return {
                "all_checksums_valid": False,
                "errors": [f"missing manifest: {manifest_path}"],
                "checked": [],
            }
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    checksums = manifest.get("checksums") or {}
    if not isinstance(checksums, dict) or not checksums:
        return {
            "all_checksums_valid": False,
            "errors": ["manifest.checksums missing or empty"],
            "checked": [],
        }

    for relative, expected in checksums.items():
        path = bundle_dir / str(relative)
        _check_pair(
            label=f"manifest:{relative}",
            path=path,
            expected=expected,
            errors=errors,
            checked=checked,
        )
    return {
        "all_checksums_valid": not errors,
        "errors": errors,
        "checked": checked,
    }


def validate_checksum_references(
    references: list[dict[str, Any]],
    *,
    root: Path | None = None,
) -> dict[str, Any]:
    """Validate arbitrary ``{label, path, expected}`` checksum references.

    ``path`` may be absolute or relative to ``root``.
    """
    errors: list[str] = []
    checked: list[dict[str, Any]] = []
    for ref in references:
        label = str(ref.get("label") or ref.get("path") or "unnamed")
        raw_path = ref.get("path")
        if raw_path is None:
            errors.append(f"missing path for checksum reference: {label}")
            continue
        path = Path(raw_path)
        if not path.is_absolute():
            if root is None:
                errors.append(f"relative path without root: {label}")
                continue
            path = root / path
        _check_pair(
            label=label,
            path=path,
            expected=ref.get("expected") or ref.get("sha256") or ref.get("checksum"),
            errors=errors,
            checked=checked,
        )
    return {
        "all_checksums_valid": not errors,
        "errors": errors,
        "checked": checked,
    }


def validate_registry_checksums(
    registry: dict[str, Any],
    *,
    root: Path,
) -> dict[str, Any]:
    """Validate case/prediction/result SHA fields recorded in a result registry."""
    references: list[dict[str, Any]] = []
    for entry in registry.get("entries") or []:
        split = entry.get("split") or "unknown"
        if entry.get("cases") and entry.get("cases_sha256"):
            references.append(
                {
                    "label": f"registry:{split}:cases",
                    "path": entry["cases"],
                    "expected": entry["cases_sha256"],
                }
            )
        if entry.get("predictions") and entry.get("predictions_sha256"):
            references.append(
                {
                    "label": f"registry:{split}:predictions",
                    "path": entry["predictions"],
                    "expected": entry["predictions_sha256"],
                }
            )
        result = entry.get("result") or {}
        if result.get("path") and result.get("sha256"):
            references.append(
                {
                    "label": f"registry:{split}:result",
                    "path": result["path"],
                    "expected": result["sha256"],
                }
            )
    return validate_checksum_references(references, root=root)


def validate_checksums(
    *,
    bundle_dirs: list[Path] | None = None,
    references: list[dict[str, Any]] | None = None,
    registry: dict[str, Any] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Aggregate checksum validation across manifests, registry, and free-form refs."""
    errors: list[str] = []
    checked: list[dict[str, Any]] = []

    for bundle_dir in bundle_dirs or []:
        report = validate_manifest_checksums(bundle_dir)
        errors.extend(report["errors"])
        checked.extend(report["checked"])

    if registry is not None:
        if root is None:
            errors.append("registry checksum validation requires root")
        else:
            report = validate_registry_checksums(registry, root=root)
            errors.extend(report["errors"])
            checked.extend(report["checked"])

    if references:
        report = validate_checksum_references(references, root=root)
        errors.extend(report["errors"])
        checked.extend(report["checked"])

    return {
        "all_checksums_valid": not errors,
        "errors": errors,
        "checked": checked,
    }
