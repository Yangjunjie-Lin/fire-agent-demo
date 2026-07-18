"""Compare two staging trees after normalizing volatile fields."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


NORMALIZED_JSON_KEYS = frozenset(
    {
        "timestamp_utc",
        "timestamp",
        "latency_ms",
        "run_id",
        "duration_ms",
        "runtime_ms",
        "elapsed_ms",
        "duration",
        "time",
        "started_at",
        "finished_at",
        "junit_duration",
        "tmpdir",
        "temp_dir",
        "temporary_directory",
    }
)

NORMALIZED_PATH_KEYS = frozenset(
    {
        "path",
        "cwd",
        "staging_root",
        "output_dir",
        "reports_dir",
        "bundle_dir",
    }
)


def normalize_for_compare(value: Any, *, staging_markers: tuple[str, ...] = ()) -> Any:
    """Drop volatile keys and normalize path separators / staging prefixes."""
    markers = staging_markers or (
        "outputs/freeze_staging/",
        "outputs\\freeze_staging\\",
    )
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if key in NORMALIZED_JSON_KEYS:
                continue
            if (
                key.endswith("_path")
                or key.endswith("_dir")
                or key in NORMALIZED_PATH_KEYS
            ):
                if isinstance(item, str):
                    text = item.replace("\\", "/")
                    for marker in markers:
                        marker_norm = marker.replace("\\", "/")
                        if marker_norm in text:
                            text = text.split(marker_norm, 1)[-1]
                    out[key] = text
                    continue
            out[key] = normalize_for_compare(item, staging_markers=markers)
        return out
    if isinstance(value, list):
        return [normalize_for_compare(item, staging_markers=markers) for item in value]
    if isinstance(value, str):
        return value.replace("\\", "/")
    return value


def canonical_file_digest(
    path: Path,
    *,
    staging_markers: tuple[str, ...] = (),
) -> str | None:
    if not path.is_file():
        return None
    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            normalized = normalize_for_compare(payload, staging_markers=staging_markers)
            text = json.dumps(
                normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            )
            return hashlib.sha256(text.encode("utf-8")).hexdigest()
        except Exception:
            pass
    if suffix in {".jsonl", ".md", ".txt", ".xml"}:
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\\", "/")
        for marker in staging_markers or ("outputs/freeze_staging/",):
            marker_norm = marker.replace("\\", "/")
            # Strip absolute staging prefixes if present.
            parts = text.split(marker_norm)
            if len(parts) > 1:
                text = parts[-1] if marker_norm in text else text
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _collect_relative_files(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    rels: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rels.append(path.relative_to(root).as_posix())
    return rels


def compare_deterministic_trees(
    first: Path,
    second: Path,
    relative_paths: list[str] | None = None,
    *,
    staging_markers: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Compare two staging trees; optionally restrict to ``relative_paths``."""
    mismatches: list[dict[str, str]] = []
    compared = 0

    if relative_paths is None:
        rels = sorted(set(_collect_relative_files(first)) | set(_collect_relative_files(second)))
    else:
        rels = list(relative_paths)

    for rel in rels:
        a = first / rel
        b = second / rel
        if not a.is_file() or not b.is_file():
            mismatches.append({"path": rel, "reason": "missing_in_one_run"})
            continue
        da = canonical_file_digest(a, staging_markers=staging_markers)
        db = canonical_file_digest(b, staging_markers=staging_markers)
        compared += 1
        if da != db:
            mismatches.append(
                {
                    "path": rel,
                    "reason": "digest_mismatch",
                    "a": da or "",
                    "b": db or "",
                }
            )

    return {
        "deterministic_regeneration_passed": not mismatches,
        "compared_file_count": compared,
        "mismatches": mismatches,
        "normalized_fields": sorted(NORMALIZED_JSON_KEYS),
    }
