"""Detect mock / fixture contamination under formal interop output trees."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _load_json_maybe(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _iter_json_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    files: list[Path] = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".json", ".jsonl"}:
            files.append(path)
    return files


def _scan_mapping(payload: dict[str, Any], *, rel: str, errors: list[str]) -> None:
    model_id = payload.get("model_id")
    if model_id is None and isinstance(payload.get("model_control"), dict):
        model_id = payload["model_control"].get("model_id")
    if isinstance(model_id, str) and "mock" in model_id.lower():
        errors.append(f"{rel}: mock model_id={model_id!r}")

    llm_mode = payload.get("llm_mode")
    if isinstance(llm_mode, str) and llm_mode.lower() == "mock":
        errors.append(f"{rel}: llm_mode=mock")

    for key in ("prediction_path", "predictions_path", "path", "source_path"):
        value = payload.get(key)
        if isinstance(value, str):
            normalized = value.replace("\\", "/")
            if "/fixtures/" in normalized or "dummy" in normalized.lower():
                errors.append(f"{rel}: fixture path in {key}={value!r}")

    # Leaderboard / result rows must not claim formal while being mock.
    if payload.get("formal_result") is False and (
        (isinstance(model_id, str) and "mock" in model_id.lower())
        or (isinstance(llm_mode, str) and llm_mode.lower() == "mock")
        or "formal" in rel.replace("\\", "/").lower()
    ):
        # formal_result=false inside a formal/ tree is itself a contamination signal
        # when the artifact is presented as a formal leaderboard entry.
        if "leaderboard" in rel.lower() or payload.get("rankable") is True:
            errors.append(f"{rel}: formal_result=false in formal leaderboard context")

    leaderboard = payload.get("leaderboard_table") or payload.get("leaderboard") or []
    if isinstance(leaderboard, list):
        for index, row in enumerate(leaderboard):
            if not isinstance(row, dict):
                continue
            if row.get("formal_result") is False:
                errors.append(f"{rel}: leaderboard[{index}].formal_result=false")
            row_model = row.get("model_id")
            if isinstance(row_model, str) and "mock" in row_model.lower():
                errors.append(f"{rel}: leaderboard[{index}] mock model_id={row_model!r}")
            if isinstance(row.get("llm_mode"), str) and row["llm_mode"].lower() == "mock":
                errors.append(f"{rel}: leaderboard[{index}] llm_mode=mock")


def _scan_jsonl_line(obj: Any, *, rel: str, line_no: int, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        return
    prefix = f"{rel}:{line_no}"
    _scan_mapping(obj, rel=prefix, errors=errors)


def scan_formal_tree(formal_root: Path) -> dict[str, Any]:
    """Scan a single ``.../formal/`` directory for mock contamination."""
    errors: list[str] = []
    if not formal_root.exists():
        return {
            "mock_formal_isolation_passed": True,
            "errors": [],
            "scanned_root": str(formal_root).replace("\\", "/"),
            "note": "formal root absent",
        }

    for path in _iter_json_files(formal_root):
        rel = str(path).replace("\\", "/")
        # Path-level fixture markers.
        if any(marker in rel.lower() for marker in ("/fixtures/", "dummy")):
            errors.append(f"{rel}: fixture path under formal/")

        if path.suffix.lower() == ".jsonl":
            for line_no, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    errors.append(f"{rel}:{line_no}: invalid jsonl ({exc})")
                    continue
                _scan_jsonl_line(obj, rel=rel, line_no=line_no, errors=errors)
            continue

        payload = _load_json_maybe(path)
        if payload is None:
            continue
        if isinstance(payload, dict):
            _scan_mapping(payload, rel=rel, errors=errors)
        elif isinstance(payload, list):
            for index, item in enumerate(payload):
                if isinstance(item, dict):
                    _scan_mapping(item, rel=f"{rel}[{index}]", errors=errors)

        # Raw text fallback for mock_offline / llm_mode markers.
        text = path.read_text(encoding="utf-8")
        if "mock_offline" in text:
            if not any("mock_offline" in err for err in errors if rel in err):
                errors.append(f"{rel}: contains mock_offline")
        if '"llm_mode": "mock"' in text or '"llm_mode":"mock"' in text:
            if not any("llm_mode=mock" in err for err in errors if rel in err):
                errors.append(f"{rel}: contains llm_mode=mock")

    return {
        "mock_formal_isolation_passed": not errors,
        "errors": errors,
        "scanned_root": str(formal_root).replace("\\", "/"),
    }


def validate_mock_formal_isolation(
    *,
    repo_root: Path | None = None,
    formal_roots: list[Path] | None = None,
    interop_root: Path | None = None,
) -> dict[str, Any]:
    """Scan ``outputs/interop/**/formal/`` (or explicit roots) for mock leakage."""
    roots: list[Path] = []
    if formal_roots:
        roots.extend(formal_roots)
    else:
        base = interop_root
        if base is None and repo_root is not None:
            base = repo_root / "outputs" / "interop"
        if base is not None and base.exists():
            roots.extend(sorted(p for p in base.rglob("formal") if p.is_dir()))

    errors: list[str] = []
    scanned: list[str] = []
    if not roots:
        # No formal trees yet: isolation holds vacuously.
        return {
            "mock_formal_isolation_passed": True,
            "errors": [],
            "scanned_roots": [],
        }

    for root in roots:
        report = scan_formal_tree(root)
        scanned.append(report.get("scanned_root") or str(root))
        errors.extend(report["errors"])

    return {
        "mock_formal_isolation_passed": not errors,
        "errors": errors,
        "scanned_roots": scanned,
    }
